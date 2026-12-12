"""Illustrated antique-map theme: parchment land, deep teal sea with bathymetric contour lines,
inked coastlines, soft land shadow, terracotta territories and dashed animated routes.

Everything is procedural (numpy + matplotlib + Pillow) so it runs on CPU with modest memory.
"""

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from matplotlib.collections import PolyCollection, LineCollection

from .basemap import WorldSprite, _fig, _to_image, _shifts, _visible
from ..geo import merc

MAX_PIXELS_ILLU = 14_000_000

# Narrow straits are carved so they stay visible at small scales (otherwise both coasts merge).
STRAITS = {
    "gibraltar": [(-6.05, 35.92), (-5.75, 35.93), (-5.6, 35.96), (-5.45, 35.99), (-5.3, 36.03)],
    "bosphorus": [(28.98, 41.0), (29.05, 41.1), (29.1, 41.22)],
    "messina": [(15.62, 38.15), (15.64, 38.27)],
}
# Approximate axes of major mountain ranges (lon, lat) for hand-drawn peak symbols.
RANGES = {
    "high_atlas": [(-9.4, 30.75), (-8.0, 31.1), (-6.8, 31.5), (-5.5, 32.0), (-4.5, 32.4)],
    "anti_atlas": [(-9.3, 29.7), (-8.0, 30.1), (-6.8, 30.5)],
    "middle_atlas": [(-5.6, 32.9), (-4.8, 33.4), (-4.0, 33.9)],
    "rif": [(-5.4, 35.15), (-4.6, 35.0), (-3.8, 34.95)],
    "saharan_atlas": [(-1.0, 32.9), (1.0, 33.6), (3.0, 34.4), (5.0, 34.9)],
    "tell_atlas": [(0.5, 35.6), (2.5, 36.2), (4.5, 36.4), (6.0, 36.4)],
    "sierra_nevada": [(-3.7, 37.05), (-3.0, 37.1)],
    "sierra_morena": [(-6.8, 38.1), (-5.5, 38.3), (-4.2, 38.4), (-3.0, 38.4)],
    "sistema_central": [(-6.8, 40.25), (-5.5, 40.35), (-4.3, 40.7), (-3.4, 41.1)],
    "iberian_system": [(-3.0, 41.9), (-1.9, 41.0), (-1.0, 40.3)],
    "cantabrian": [(-7.2, 43.0), (-5.5, 43.05), (-4.0, 43.05)],
    "pyrenees": [(-1.5, 43.0), (0.0, 42.75), (1.5, 42.55), (2.8, 42.45)],
    "alps": [(6.0, 44.5), (7.0, 45.8), (8.5, 46.4), (10.5, 46.6), (13.0, 46.9)],
}  # numpy work per pixel is heavier than plain rendering

PAPER = np.array([236, 220, 186], np.float32)  # parchment
PAPER_EDGE = np.array([206, 176, 128], np.float32)  # hand-coloured coastal band
INK = (78, 50, 30)  # sepia ink
SEA_SHALLOW = np.array([58, 150, 150], np.float32)
SEA_DEEP = np.array([18, 78, 96], np.float32)
CONTOUR = np.array([150, 210, 205], np.float32)
TERRACOTTA = (196, 84, 58)
TERRACOTTA_INK = (120, 40, 24)
ROUTE = (140, 38, 26)


@lru_cache(maxsize=2)
def paper_tile(n=1024, seed=5):
    """Tileable paper texture: multi-scale noise + fibres + a few soft stains. Values ~0.86..1.06."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((n, n), np.float32)
    for scale, amp in ((4, 0.035), (16, 0.03), (64, 0.025), (256, 0.02)):
        small = rng.standard_normal((max(2, n // scale), max(2, n // scale))).astype(np.float32)
        img = Image.fromarray(((small - small.min()) / (np.ptp(small) + 1e-6) * 255).astype(np.uint8))
        img = img.resize((n, n), Image.Resampling.BICUBIC)
        acc += (np.asarray(img, np.float32) / 255 - 0.5) * 2 * amp
    fib = Image.new("L", (n, n), 128)
    d = ImageDraw.Draw(fib)
    for _ in range(900):
        x, y = rng.uniform(0, n, 2)
        a = rng.uniform(0, math.pi)
        L = rng.uniform(6, 30)
        c = int(rng.choice([110, 150]))
        d.line([(x, y), (x + math.cos(a) * L, y + math.sin(a) * L)], fill=c, width=1)
    acc += (np.asarray(fib.filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255 - 0.5) * 0.05
    for _ in range(6):
        cx, cy, r = rng.uniform(0, n), rng.uniform(0, n), rng.uniform(60, 180)
        y, x = np.ogrid[:n, :n]
        dd = np.minimum(np.abs(x - cx), n - np.abs(x - cx)) ** 2 + np.minimum(np.abs(y - cy), n - np.abs(y - cy)) ** 2
        acc -= 0.035 * np.exp(-dd / (2 * r * r))
    return 1.0 + acc


def _mirror(tex):
    """Mirror-tile so repeated tiles have no visible seams."""
    top = np.concatenate([tex, tex[:, ::-1]], 1)
    return np.concatenate([top, top[::-1, :]], 0)


def tiled(tex, h, w, scale=1.0):
    tex = _mirror(tex)
    if scale != 1.0:
        n = max(64, int(tex.shape[0] * scale))
        tex = (
            np.asarray(
                Image.fromarray(((tex - 0.8) / 0.4 * 255).clip(0, 255).astype(np.uint8)).resize((n, n), Image.Resampling.BILINEAR),
                np.float32,
            )
            / 255
            * 0.4
            + 0.8
        )
    reps = (h // tex.shape[0] + 1, w // tex.shape[1] + 1)
    return np.tile(tex, reps)[:h, :w]


def render_illustrated_base(proj, region, scale, out_h=1080):
    from scipy.ndimage import distance_transform_edt, gaussian_filter

    w, h = (region[2] - region[0]) * scale, (region[3] - region[1]) * scale
    if w * h > MAX_PIXELS_ILLU:
        scale *= math.sqrt(MAX_PIXELS_ILLU / (w * h))
    wpx = max(8, int(round((region[2] - region[0]) * scale)))
    hpx = max(8, int(round((region[3] - region[1]) * scale)))
    region = (region[0], region[1], region[0] + wpx / scale, region[1] + hpx / scale)
    u = max(0.8, out_h / 1080.0)
    # ---- land mask
    fig, canvas, ax = _fig(wpx, hpx, region, (0, 0, 0, 1))
    polys, edges = [], []
    for a3, d in proj.country.items():
        for s in _shifts(region):
            if not _visible(d["bbox"], region, s):
                continue
            for outer, r in d["rings"]:
                rr = r + np.array([s, 0])
                if outer:
                    polys.append(rr)
                    edges.append(rr)
    ax.add_collection(PolyCollection(polys, facecolors=[(1, 1, 1, 1)], edgecolors="none", linewidths=0))
    straits = [np.column_stack(merc(np.array(l)[:, 0], np.array(l)[:, 1])) for l in STRAITS.values()]
    ax.add_collection(LineCollection(straits, colors=[(0, 0, 0, 1)], linewidths=6.5 * u, capstyle="round"))
    land = np.asarray(_to_image(canvas, "RGB").convert("L"), np.float32) / 255
    fig.clear()
    landb = land > 0.5
    # ---- sea: depth gradient + contour lines from distance to coast
    dist = distance_transform_edt(~landb).astype(np.float32)
    spacing = 13.0 * u
    depth = np.clip(dist / (spacing * 9), 0, 1) ** 0.7
    sea = SEA_SHALLOW[None, None, :] * (1 - depth[..., None]) + SEA_DEEP[None, None, :] * depth[..., None]
    k = dist / spacing
    frac = np.abs(k - np.round(k)) * spacing
    line = np.clip(1.2 * u - frac, 0, 1) * (np.round(k) >= 1) * (np.round(k) <= 7) * np.clip(1.15 - np.round(k) / 8, 0, 1)
    sea = sea * (1 - 0.55 * line[..., None]) + CONTOUR[None, None, :] * (0.55 * line[..., None])
    # soft cast shadow of land onto the sea
    sh = gaussian_filter(np.roll(np.roll(land, int(5 * u), 0), int(4 * u), 1), 4 * u)
    sea *= (1 - 0.35 * sh * (~landb))[..., None]
    # ---- land: parchment + coloured coastal band + paper texture
    dl = distance_transform_edt(landb).astype(np.float32)
    band = np.clip(1 - dl / (16 * u), 0, 1) ** 1.6
    land_rgb = PAPER[None, None, :] * (1 - 0.55 * band[..., None]) + PAPER_EDGE[None, None, :] * (0.55 * band[..., None])
    a = np.clip(land, 0, 1)[..., None]
    rgb = sea * (1 - a) + land_rgb * a
    # inked coastline straight from the mask: no modern political borders on historical maps
    coast = np.clip(1.6 * u - dist, 0, 1) * (~landb) + np.clip(0.9 * u - dl, 0, 1) * landb
    coast = gaussian_filter(coast.astype(np.float32), 0.6)
    ink = np.array(INK, np.float32)
    rgb = rgb * (1 - 0.92 * coast[..., None]) + ink[None, None, :] * (0.92 * coast[..., None])
    rgb *= tiled(paper_tile(), hpx, wpx, 1.0)[..., None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
    del dist, dl, sea, land_rgb, rgb, coast
    # ---- inked coastline, lakes, major rivers
    fig, canvas, ax = _fig(wpx, hpx, region, (0, 0, 0, 0))
    fig.patch.set_alpha(0)
    ink = tuple(c / 255 for c in INK)
    lakes = [l + np.array([s, 0]) for rank, l in proj.lakes for s in _shifts(region) if rank <= 3]
    if lakes:
        ax.add_collection(PolyCollection(lakes, facecolors=[(0.30, 0.62, 0.62, 1)], edgecolors=[ink + (0.8,)], linewidths=1.0 * u))
    rivers = [l + np.array([s, 0]) for rank, name, l in proj.rivers for s in _shifts(region) if rank <= 4]
    if rivers:
        ax.add_collection(LineCollection(rivers, colors=[(0.24, 0.52, 0.56, 0.9)], linewidths=1.3 * u))
    over = _to_image(canvas, "RGBA")
    fig.clear()
    img = img.convert("RGBA")
    img.alpha_composite(over)
    _decorate(img, region, scale, u, landb)
    return WorldSprite(img.convert("RGB"), region, scale)


def _to_px(lon, lat, region, scale):
    x, y = merc(lon, lat)
    return (float(x) - region[0]) * scale, (float(y) - region[1]) * scale


def _peak(d, x, y, h, wdt, u, rng):
    """One hand-drawn mountain: curved flanks, a slightly off-centre summit, shaded side with hatching."""
    sx = x + rng.uniform(-0.12, 0.12) * wdt
    top = (sx, y - h * 0.62)
    base_l, base_r = (x - wdt * 0.6, y + h * 0.38), (x + wdt * 0.6, y + h * 0.38)

    def curve(a, b, bulge, n=8):
        out = []
        for i in range(n + 1):
            t = i / n
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            nx, ny = -(b[1] - a[1]), (b[0] - a[0])
            cx, cy = mx + nx * bulge, my + ny * bulge
            out.append(
                ((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * cx + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * cy + t * t * b[1])
            )
        return out

    left = curve(base_l, top, -0.08)
    right = curve(top, base_r, -0.08)
    d.polygon(left + right[1:], fill=(220, 198, 158, 255))
    mid = (sx + wdt * 0.06, y + h * 0.38)
    d.polygon([top] + right[1:] + [mid], fill=(184, 154, 112, 255))
    for k in range(4):  # hatching on the shaded flank
        t = 0.3 + k * 0.16
        p0 = (top[0] + (base_r[0] - top[0]) * t, top[1] + (base_r[1] - top[1]) * t)
        p1 = (p0[0] - wdt * 0.12, p0[1] + h * 0.18)
        d.line([p0, p1], fill=INK + (150,), width=max(1, int(0.9 * u)))
    d.line(left + right[1:], fill=INK + (255,), width=max(1, int(1.4 * u)), joint="curve")


def _decorate(img, region, scale, u, landb):
    """Hand-drawn peaks along mountain ranges + light dune strokes in the Sahara."""
    d = ImageDraw.Draw(img)
    Hh, Ww = landb.shape
    px_per_deg = scale / 360.0
    size = float(np.clip(px_per_deg * 0.55, 9 * u, 30 * u))  # peak size grows gently with zoom
    rng = np.random.default_rng(4)
    for name, pts in RANGES.items():
        P = np.array([_to_px(lo, la, region, scale) for lo, la in pts])
        if P[:, 0].max() < -50 or P[:, 0].min() > Ww + 50 or P[:, 1].max() < -50 or P[:, 1].min() > Hh + 50:
            continue
        seg = np.hypot(*np.diff(P, axis=0).T)
        L = seg.sum()
        n = max(2, int(L / (size * 0.9)))
        cum = np.concatenate([[0], np.cumsum(seg)])
        for i in range(n):
            s_ = (i + 0.5) / n * L
            x = np.interp(s_, cum, P[:, 0]) + rng.normal(0, size * 0.25)
            y = np.interp(s_, cum, P[:, 1]) + rng.normal(0, size * 0.25)
            xi, yi = int(x), int(y)
            if not (0 <= xi < Ww and 0 <= yi < Hh) or not landb[yi, xi]:
                continue
            h = size * rng.uniform(0.75, 1.3)
            wdt = h * rng.uniform(1.0, 1.4)
            _peak(d, x, y, h, wdt, u, rng)
    # Sahara dune strokes (decorative, only on land and inside the desert latitudes)
    for _ in range(int(Ww * Hh / (90000 / max(0.5, u)))):
        lon, lat = rng.uniform(-14, 12), rng.uniform(20, 29.5)
        x, y = _to_px(lon, lat, region, scale)
        xi, yi = int(x), int(y)
        if 0 <= xi < Ww and 0 <= yi < Hh and landb[yi, xi]:
            w_ = size * 0.8
            d.arc((x - w_, y - w_ * 0.35, x + w_, y + w_ * 0.35), 200, 340, fill=(170, 130, 84, 200), width=max(1, int(1.2 * u)))


# ------------------------------------------------------------------ frame-level finishing
@lru_cache(maxsize=2)
def paper_overlay(W, H):
    """Multiply layer (as RGB image) giving every frame a printed-on-paper feel + warm vignette."""
    tex = tiled(paper_tile(seed=9), H, W, 1.3)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((x - W / 2) / (W / 2)) ** 2 * 0.9 + ((y - H / 2) / (H / 2)) ** 2)
    vig = 1 - 0.32 * np.clip((r - 0.55) / 0.75, 0, 1) ** 1.8
    m = tex * vig
    warm = np.stack([m * 1.0, m * 0.97, m * 0.9], -1)
    return Image.fromarray(np.clip(warm * 255, 0, 255).astype(np.uint8), "RGB")


def apply_paper(frame):
    from PIL import ImageChops

    W, H = frame.size
    rgb = ImageChops.multiply(frame.convert("RGB"), paper_overlay(W, H))
    out = rgb.convert("RGBA")
    return out


# ------------------------------------------------------------------ dashed animated route
def draw_dashed_route(frame, pts, progress, t, u, color=ROUTE, width=6, dash=26, gap=16, march=40, head=True):
    """pts: screen-space polyline. Draws the first `progress` (0..1) of it with marching dashes."""
    if progress <= 0 or len(pts) < 2:
        return None
    ss = 2
    P = np.asarray(pts, np.float64)
    seg = np.hypot(*np.diff(P, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    L = cum[-1] * progress
    n = int(np.searchsorted(cum, L))
    vis = list(P[: max(1, n)])
    if n < len(P):
        a, b = P[n - 1], P[n]
        f = (L - cum[n - 1]) / max(1e-9, seg[n - 1])
        vis.append(a + (b - a) * f)
    vis = np.asarray(vis)
    x0, y0 = vis.min(0) - 40 * u
    x1, y1 = vis.max(0) + 40 * u
    W, H = frame.size
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(W, int(x1)), min(H, int(y1))
    if x1 <= x0 or y1 <= y0:
        return vis[-1]
    layer = Image.new("RGBA", ((x1 - x0) * ss, (y1 - y0) * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    Q = (vis - np.array([x0, y0])) * ss
    # halo under the dashes
    d.line([tuple(p) for p in Q], fill=(250, 240, 214, 170), width=int((width + 6) * u * ss), joint="curve")
    # marching dashes along arc length
    sq = np.hypot(*np.diff(Q, axis=0).T)
    cq = np.concatenate([[0], np.cumsum(sq)])
    period = (dash + gap) * u * ss
    off = (t * march * u * ss) % period
    s = -off
    while s < cq[-1]:
        a, b = max(0, s), min(cq[-1], s + dash * u * ss)
        if b > a:
            ia, ib = np.searchsorted(cq, a), np.searchsorted(cq, b)
            seg_pts = [np.interp(a, cq, Q[:, 0]), np.interp(a, cq, Q[:, 1])]
            pts_d = [tuple(seg_pts)] + [tuple(Q[i]) for i in range(ia, ib)] + [(np.interp(b, cq, Q[:, 0]), np.interp(b, cq, Q[:, 1]))]
            d.line(pts_d, fill=color + (255,), width=int(width * u * ss), joint="curve")
        s += period
    if head and len(Q) > 1:
        tip, prev = Q[-1], Q[max(0, len(Q) - 4)]
        ang = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
        R = 16 * u * ss
        tri = [
            (tip[0] + math.cos(ang) * R * 0.7, tip[1] + math.sin(ang) * R * 0.7),
            (tip[0] + math.cos(ang + 2.4) * R, tip[1] + math.sin(ang + 2.4) * R),
            (tip[0] + math.cos(ang - 2.4) * R, tip[1] + math.sin(ang - 2.4) * R),
        ]
        d.polygon(tri, fill=color + (255,), outline=(250, 240, 214, 255))
    frame.alpha_composite(layer.reduce(ss), (x0, y0))
    return vis[-1]


# ------------------------------------------------------------------ antique map ornaments
@lru_cache(maxsize=4)
def compass_rose(size):
    ss = 3
    S = size * ss
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S / 2
    d.ellipse((c - S * 0.42, c - S * 0.42, c + S * 0.42, c + S * 0.42), outline=INK + (200,), width=2 * ss)
    d.ellipse((c - S * 0.36, c - S * 0.36, c + S * 0.36, c + S * 0.36), outline=INK + (140,), width=1 * ss)
    for i in range(16):
        a = i * math.pi / 8
        r0, r1 = S * 0.36, S * (0.40 if i % 2 else 0.42)
        d.line([(c + math.cos(a) * r0, c + math.sin(a) * r0), (c + math.cos(a) * r1, c + math.sin(a) * r1)], fill=INK + (200,), width=ss)
    for i, (L, wdt) in enumerate(((0.47, 0.07), (0.3, 0.05))):
        for k in range(4):
            a = k * math.pi / 2 + (math.pi / 4 if i else 0) - math.pi / 2
            tip = (c + math.cos(a) * S * L, c + math.sin(a) * S * L)
            l = (c + math.cos(a + math.pi / 2) * S * wdt, c + math.sin(a + math.pi / 2) * S * wdt)
            r = (c + math.cos(a - math.pi / 2) * S * wdt, c + math.sin(a - math.pi / 2) * S * wdt)
            d.polygon([tip, l, (c, c)], fill=(196, 84, 58, 255) if (k == 0 and i == 0) else INK + (230,))
            d.polygon([tip, r, (c, c)], fill=(236, 220, 186, 255))
            d.line([tip, l, (c, c), r, tip], fill=INK + (255,), width=ss)
    d.ellipse((c - S * 0.03, c - S * 0.03, c + S * 0.03, c + S * 0.03), fill=INK + (255,))
    return img.reduce(ss)


def ink_label_sprite(text, size, color=INK, halo=(244, 232, 206)):
    from . import overlays as O
    from . import style as S

    return O.text_sprite(
        text,
        S.FONT_AR_TITLE if size >= 40 else S.FONT_AR_BODY,
        int(size),
        color,
        stroke=max(2, int(size * 0.09)),
        shadow=False,
        tracking=0,
        stroke_fill=halo,
    )


@lru_cache(maxsize=8)
def _unused():
    pass


@lru_cache(maxsize=8)
def city_marker(r):
    ss = 3
    S = r * 4 * ss
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S / 2
    R = r * ss
    d.ellipse((c - R * 1.25, c - R * 1.25, c + R * 1.25, c + R * 1.25), fill=(250, 242, 222, 255))
    d.ellipse((c - R, c - R, c + R, c + R), fill=TERRACOTTA + (255,), outline=INK + (255,), width=2 * ss)
    d.ellipse((c - R * 0.38, c - R * 0.38, c + R * 0.38, c + R * 0.38), fill=(250, 242, 222, 255))
    return img.reduce(ss)


@lru_cache(maxsize=8)
def cartouche(text, sub, W, H):
    """Antique title cartouche: parchment banner with curled ends, ink border and Arabic title."""
    from . import style as S

    u = H / 1080
    fnt = S.font(S.FONT_AR_TITLE, int(64 * u))
    fs = S.font(S.FONT_AR_BODY, int(30 * u))
    kw = S.text_kwargs(text)
    tw = fnt.getlength(text, **kw)
    w, h = int(tw + 220 * u), int(150 * u if sub else 110 * u)
    ss = 2
    img = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 26 * u * ss
    body = [
        (pad, 8 * ss),
        (w * ss - pad, 8 * ss),
        (w * ss - pad * 0.4, h * ss * 0.5),
        (w * ss - pad, h * ss - 8 * ss),
        (pad, h * ss - 8 * ss),
        (pad * 0.4, h * ss * 0.5),
    ]
    d.polygon(body, fill=(240, 226, 192, 245), outline=INK + (255,), width=3 * ss)
    inner = [(x + (12 * u * ss if x < w * ss / 2 else -12 * u * ss), y + (8 * u * ss if y < h * ss / 2 else -8 * u * ss)) for x, y in body]
    d.polygon(inner, outline=TERRACOTTA + (255,), width=2 * ss)
    img = img.reduce(ss)
    d = ImageDraw.Draw(img)
    d.text(((w - tw) / 2, 6 * u if sub else 14 * u), text, font=fnt, fill=INK + (255,), **kw)
    if sub:
        sw = fs.getlength(sub, **S.text_kwargs(sub))
        d.text(((w - sw) / 2, 92 * u), sub, font=fs, fill=TERRACOTTA_INK + (255,), **S.text_kwargs(sub))
    sh = img.getchannel("A").filter(ImageFilter.GaussianBlur(8 * u)).point(lambda v: int(v * 0.45))
    out = Image.new("RGBA", (w + int(12 * u), h + int(12 * u)), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", sh.size, (40, 26, 16, 255)), (int(6 * u), int(8 * u)), sh)
    out.alpha_composite(img)
    return out


@lru_cache(maxsize=2)
def map_frame(W, H):
    """Antique map border: double ink rule with corner ornaments."""
    u = H / 1080
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m1, m2 = int(18 * u), int(28 * u)
    d.rectangle((m1, m1, W - m1, H - m1), outline=INK + (230,), width=max(2, int(3 * u)))
    d.rectangle((m2, m2, W - m2, H - m2), outline=INK + (180,), width=max(1, int(1.2 * u)))
    for cx, cy in ((m1, m1), (W - m1, m1), (m1, H - m1), (W - m1, H - m1)):
        r = 14 * u
        d.rectangle((cx - r, cy - r, cx + r, cy + r), fill=(236, 220, 186, 255), outline=INK + (255,), width=max(2, int(2 * u)))
        d.ellipse((cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45), fill=TERRACOTTA + (255,))
    return img


@lru_cache(maxsize=32)
def panel_text(text, W, H, size=76, max_w=0.80, style="parchment"):
    """Large wrapped Arabic text on a parchment panel with ink border (hooks, final lines)."""
    from . import style as S
    from . import overlays as O

    u = min(W, H) / 1080
    fnt = S.font(S.FONT_AR_TITLE, int(size * u))
    lines = O.wrap(text, fnt, W * max_w - 80 * u)
    kw = S.text_kwargs(text)
    lh = int(size * u * 1.45)
    tw = max(fnt.getlength(l, **kw) for l in lines)
    w, h = int(tw + 90 * u), int(lh * len(lines) + 60 * u)
    ss = 2
    img = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (4 * ss, 4 * ss, w * ss - 4 * ss, h * ss - 4 * ss),
        int(26 * u * ss),
        fill=(244, 232, 204, 246),
        outline=INK + (255,),
        width=int(4 * u * ss),
    )
    d.rounded_rectangle(
        (16 * u * ss, 16 * u * ss, w * ss - 16 * u * ss, h * ss - 16 * u * ss),
        int(18 * u * ss),
        outline=TERRACOTTA + (255,),
        width=int(2 * u * ss),
    )
    img = img.reduce(ss)
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        lw = fnt.getlength(l, **kw)
        d.text(((w - lw) / 2, 22 * u + i * lh - size * u * 0.18), l, font=fnt, fill=INK + (255,), **kw)
    sh = img.getchannel("A").filter(ImageFilter.GaussianBlur(10 * u)).point(lambda v: int(v * 0.5))
    out = Image.new("RGBA", (w + int(16 * u), h + int(16 * u)), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", sh.size, (40, 26, 16, 255)), (int(8 * u), int(10 * u)), sh)
    out.alpha_composite(img)
    return out


@lru_cache(maxsize=8)
def crossed_swords(size):
    """Ink crossed-swords battle symbol on a parchment medallion."""
    ss = 3
    S_ = size * ss
    img = Image.new("RGBA", (S_, S_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S_ / 2
    d.ellipse((S_ * 0.04, S_ * 0.04, S_ * 0.96, S_ * 0.96), fill=(244, 232, 204, 255), outline=INK + (255,), width=3 * ss)
    d.ellipse((S_ * 0.1, S_ * 0.1, S_ * 0.9, S_ * 0.9), outline=TERRACOTTA + (255,), width=2 * ss)
    for sgn in (1, -1):
        a = math.radians(45 * sgn)
        dx, dy = math.sin(a), -math.cos(a)
        tip = (c + dx * S_ * 0.33, c + dy * S_ * 0.33)
        base = (c - dx * S_ * 0.22, c - dy * S_ * 0.22)
        nx, ny = -dy, dx
        w = S_ * 0.035
        d.polygon(
            [(base[0] + nx * w, base[1] + ny * w), (tip[0], tip[1]), (base[0] - nx * w, base[1] - ny * w)],
            fill=(214, 216, 220, 255),
            outline=INK + (255,),
        )
        g0 = (base[0] + nx * S_ * 0.09, base[1] + ny * S_ * 0.09)
        g1 = (base[0] - nx * S_ * 0.09, base[1] - ny * S_ * 0.09)
        d.line([g0, g1], fill=INK + (255,), width=4 * ss)
        hilt = (c - dx * S_ * 0.33, c - dy * S_ * 0.33)
        d.line([base, hilt], fill=(120, 70, 40, 255), width=5 * ss)
    return img.reduce(ss)
