"""Anti-aliased vector map layers rendered with matplotlib (Agg) into world-anchored sprites."""

import math
from collections import OrderedDict

import numpy as np
import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.collections import PolyCollection, LineCollection  # noqa: E402
from PIL import Image  # noqa: E402

from ..geo import merc  # noqa: E402
from . import style as S  # noqa: E402

MAX_PIXELS = 42_000_000  # per sprite (~170 MB RGBA) keeps memory well under the 16 GB target


class WorldSprite:
    """An image covering a mercator-world rectangle at a given scale (pixels per world unit)."""

    def __init__(self, img, region, scale):
        self.img = img
        self.region = region  # x0, y0, x1, y1 (world units)
        self.scale = scale

    def draw(self, frame, cam, opacity=1.0):
        if opacity <= 0.003:
            return
        x0, y0, x1, y1 = self.region
        vx0, vy0, vx1, vy1 = cam.world_rect()
        ix0, iy0, ix1, iy1 = max(x0, vx0), max(y0, vy0), min(x1, vx1), min(y1, vy1)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        sx0, sy0 = cam.to_screen(ix0, iy0)
        sx1, sy1 = cam.to_screen(ix1, iy1)
        dx0, dy0 = int(math.floor(sx0)), int(math.floor(sy0))
        dx1, dy1 = int(math.ceil(sx1)), int(math.ceil(sy1))
        dw, dh = dx1 - dx0, dy1 - dy0
        if dw <= 0 or dh <= 0:
            return
        # world rect that exactly corresponds to the integer destination box
        wx0, wy0 = cam.to_world(dx0, dy0)
        wx1, wy1 = cam.to_world(dx1, dy1)
        src = ((wx0 - x0) * self.scale, (wy0 - y0) * self.scale, (wx1 - x0) * self.scale, (wy1 - y0) * self.scale)
        ratio = (src[2] - src[0]) / dw
        resample = Image.Resampling.BILINEAR
        if ratio > 2.2:  # strong minification: pre-reduce to avoid aliasing
            f = int(ratio // 1.5)
            small = self.img.reduce(f) if f > 1 else self.img
            src = tuple(v / f for v in src)
            patch = small.transform((dw, dh), Image.Transform.EXTENT, src, resample)
        else:
            patch = self.img.transform((dw, dh), Image.Transform.EXTENT, src, resample)
        if patch.mode != "RGBA":
            frame.paste(patch, (dx0, dy0))
            return
        if opacity < 0.999:
            a = patch.getchannel("A").point(lambda v: int(v * opacity))
            patch.putalpha(a)
        frame.alpha_composite(patch, (max(dx0, 0), max(dy0, 0)), (max(-dx0, 0), max(-dy0, 0)))


class Projected:
    """World geometry pre-projected to mercator units (done once)."""

    def __init__(self, world):
        self.world = world
        self.country = {}
        for c in world.countries:
            rings = []
            for pl in c.polys:
                for k, r in enumerate(pl):
                    x, y = merc(r[:, 0], r[:, 1])
                    rings.append((k == 0, np.column_stack([x, y])))
            xs = np.concatenate([r[:, 0] for _, r in rings])
            ys = np.concatenate([r[:, 1] for _, r in rings])
            self.country[c.a3] = {"rings": rings, "bbox": (xs.min(), ys.min(), xs.max(), ys.max())}
        self.rivers = []
        for r in world.rivers:
            for l in r["lines"]:
                x, y = merc(l[:, 0], l[:, 1])
                self.rivers.append((r["rank"], r["name"], np.column_stack([x, y])))
        self.lakes = []
        for lk in world.lakes:
            for pl in lk["polys"]:
                x, y = merc(pl[0][:, 0], pl[0][:, 1])
                self.lakes.append((lk["rank"], np.column_stack([x, y])))
        grat = []
        for lon in range(-180, 181, 15):
            lat = np.linspace(-85, 85, 60)
            x, y = merc(np.full_like(lat, lon), lat)
            grat.append(np.column_stack([x, y]))
        for lat in range(-75, 76, 15):
            lon = np.linspace(-180, 180, 120)
            x, y = merc(lon, np.full_like(lon, lat))
            grat.append(np.column_stack([x, y]))
        self.graticule = grat

    def line_of(self, lonlat):
        x, y = merc(lonlat[:, 0], lonlat[:, 1])
        return np.column_stack([x, y])


def _fig(wpx, hpx, region, face):
    fig = Figure(figsize=(wpx / 72.0, hpx / 72.0), dpi=72, facecolor=face)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(region[0], region[2])
    ax.set_ylim(region[3], region[1])
    ax.set_axis_off()
    ax.set_facecolor(face)
    return fig, canvas, ax


def _to_image(canvas, mode):
    canvas.draw()
    buf = np.asarray(canvas.buffer_rgba())
    img = Image.fromarray(buf.copy(), "RGBA")
    return img if mode == "RGBA" else img.convert("RGB")


def _visible(bbox, region, shift):
    return not (bbox[2] + shift < region[0] or bbox[0] + shift > region[2] or bbox[3] < region[1] or bbox[1] > region[3])


def _shifts(region):
    sh = [0.0]
    if region[0] < 0:
        sh.append(-1.0)
    if region[2] > 1:
        sh.append(1.0)
    return sh


def clamp_scale(region, scale):
    w, h = (region[2] - region[0]) * scale, (region[3] - region[1]) * scale
    if w * h > MAX_PIXELS:
        scale *= math.sqrt(MAX_PIXELS / (w * h))
    return scale


HISTORICAL = {
    "ocean": (8, 16, 26),
    "land": (38, 35, 33),
    "land_dim": (32, 30, 28),
    "coast": (150, 124, 86),
    "border_alpha": 0.0,
    "graticule": (24, 34, 44),
    "river": (92, 150, 180),
    "lake": (14, 30, 44),
}


def render_base(proj, region, scale, out_h=1080, dim=None, theme=None):
    """Ocean + land + borders + lakes + rivers. `dim` = set of a3 codes drawn darker (focus effect).

    theme="historical": warm parchment-dark land, coastlines only (no modern borders) for history maps."""
    th = HISTORICAL if theme == "historical" else None
    scale = clamp_scale(region, scale)
    wpx = max(8, int(round((region[2] - region[0]) * scale)))
    hpx = max(8, int(round((region[3] - region[1]) * scale)))
    region = (region[0], region[1], region[0] + wpx / scale, region[1] + hpx / scale)
    lw = max(0.6, out_h / 1080.0)
    zoom = scale / out_h  # ~ how many screen-heights the world spans
    OCEAN = th["ocean"] if th else S.OCEAN
    LAND = th["land"] if th else S.LAND
    LAND_DIM = th["land_dim"] if th else S.LAND_DIM
    COAST = th["coast"] if th else S.COAST
    RIVER = th["river"] if th else S.RIVER
    LAKE = th["lake"] if th else S.LAKE
    GRAT = th["graticule"] if th else S.GRATICULE
    border_alpha = th["border_alpha"] if th else 0.85
    fig, canvas, ax = _fig(wpx, hpx, region, S.mpl(OCEAN))
    # graticule
    gl = [g + np.array([s, 0]) for s in _shifts(region) for g in proj.graticule]
    ax.add_collection(LineCollection(gl, colors=[S.mpl(GRAT, 0.9)], linewidths=0.8 * lw, zorder=1))
    polys, cols, edges = [], [], []
    for a3, d in proj.country.items():
        for s in _shifts(region):
            if not _visible(d["bbox"], region, s):
                continue
            for outer, r in d["rings"]:
                rr = r + np.array([s, 0])
                if outer:
                    polys.append(rr)
                    cols.append(S.mpl(LAND_DIM if dim and a3 in dim else LAND))
                edges.append(rr)
    ax.add_collection(
        LineCollection(edges, colors=[S.mpl(COAST, 0.22)], linewidths=5.0 * lw, zorder=2, capstyle="round", joinstyle="round")
    )
    # edgecolor = facecolor hides the hairline seams between neighbouring countries
    ax.add_collection(
        PolyCollection(polys, facecolors=cols, edgecolors=cols if border_alpha == 0 else "none", linewidths=0.6, zorder=3, antialiased=True)
    )
    lakes = [l + np.array([s, 0]) for rank, l in proj.lakes for s in _shifts(region) if rank <= 2 + zoom * 1.2]
    if lakes:
        ax.add_collection(PolyCollection(lakes, facecolors=[S.mpl(LAKE)], edgecolors=[S.mpl(RIVER, 0.35)], linewidths=0.6 * lw, zorder=4))
    rivers = [l + np.array([s, 0]) for rank, name, l in proj.rivers for s in _shifts(region) if rank <= 1 + zoom * 0.9]
    if rivers:
        ax.add_collection(LineCollection(rivers, colors=[S.mpl(RIVER, 0.45)], linewidths=0.9 * lw, zorder=5))
    if border_alpha > 0:
        ax.add_collection(LineCollection(edges, colors=[S.mpl(S.BORDER, border_alpha)], linewidths=0.9 * lw, zorder=6))
    else:  # coastline only: draw the outline of land against sea by stroking land polygons once with coast colour underneath
        pass
    img = _to_image(canvas, "RGB")
    fig.clear()
    return WorldSprite(img, region, scale)


def render_highlight(proj, a3s, region, scale, color, out_h=1080, fill_alpha=0.55, glow=True):
    """Transparent sprite with filled + glowing outline for the given countries."""
    scale = clamp_scale(region, scale)
    wpx = max(8, int(round((region[2] - region[0]) * scale)))
    hpx = max(8, int(round((region[3] - region[1]) * scale)))
    region = (region[0], region[1], region[0] + wpx / scale, region[1] + hpx / scale)
    lw = max(0.8, out_h / 1080.0)
    fig, canvas, ax = _fig(wpx, hpx, region, (0, 0, 0, 0))
    fig.patch.set_alpha(0)
    polys, edges = [], []
    for a3 in a3s:
        d = proj.country.get(a3)
        if not d:
            continue
        for s in _shifts(region):
            for outer, r in d["rings"]:
                rr = r + np.array([s, 0])
                if outer:
                    polys.append(rr)
                edges.append(rr)
    if glow:
        for w, a in ((14, 0.06), (9, 0.10), (5, 0.18)):
            ax.add_collection(LineCollection(edges, colors=[S.mpl(color, a)], linewidths=w * lw, capstyle="round", joinstyle="round"))
    ax.add_collection(PolyCollection(polys, facecolors=[S.mpl(color, fill_alpha)], edgecolors="none"))
    ax.add_collection(LineCollection(edges, colors=[S.mpl(tuple(min(255, int(c * 1.15 + 20)) for c in color), 1.0)], linewidths=2.0 * lw))
    img = _to_image(canvas, "RGBA")
    fig.clear()
    return WorldSprite(img, region, scale)


def render_lines(lines, region, scale, color, width_px, out_h=1080, glow=True):
    scale = clamp_scale(region, scale)
    wpx = max(8, int(round((region[2] - region[0]) * scale)))
    hpx = max(8, int(round((region[3] - region[1]) * scale)))
    region = (region[0], region[1], region[0] + wpx / scale, region[1] + hpx / scale)
    lw = max(0.8, out_h / 1080.0)
    fig, canvas, ax = _fig(wpx, hpx, region, (0, 0, 0, 0))
    fig.patch.set_alpha(0)
    if glow:
        ax.add_collection(
            LineCollection(lines, colors=[S.mpl(color, 0.15)], linewidths=width_px * 3.5 * lw, capstyle="round", joinstyle="round")
        )
    ax.add_collection(LineCollection(lines, colors=[S.mpl(color, 1.0)], linewidths=width_px * lw, capstyle="round", joinstyle="round"))
    img = _to_image(canvas, "RGBA")
    fig.clear()
    return WorldSprite(img, region, scale)


class SpriteCache:
    def __init__(self, n=10):
        self.n = n
        self.d = OrderedDict()

    def get(self, key, fn):
        if key in self.d:
            self.d.move_to_end(key)
            return self.d[key]
        v = fn()
        self.d[key] = v
        while len(self.d) > self.n:
            self.d.popitem(last=False)
        return v


def _wobble(poly, seed=0, step_deg=0.25, amp_deg=0.12):
    """Densify a lon/lat polygon and add smooth low-frequency noise: a hand-inked border look."""
    a = np.asarray(poly, dtype=np.float64)
    if not np.allclose(a[0], a[-1]):
        a = np.vstack([a, a[:1]])
    out = []
    for p0, p1 in zip(a[:-1], a[1:]):
        n = max(1, int(np.hypot(*(p1 - p0)) / step_deg))
        for k in range(n):
            out.append(p0 + (p1 - p0) * k / n)
    out = np.array(out)
    rng = np.random.default_rng(seed)
    N = len(out)
    noise = np.zeros((N, 2))
    for f, amp in ((3, 1.0), (7, 0.5), (15, 0.25)):
        ph = rng.uniform(0, 6.28, 2)
        tt = np.arange(N) / N * 2 * np.pi * f
        noise[:, 0] += np.sin(tt + ph[0]) * amp
        noise[:, 1] += np.cos(tt + ph[1]) * amp
    return out + noise * amp_deg


def render_polys(
    lonlat_polys,
    region,
    scale,
    color,
    out_h=1080,
    fill_alpha=0.45,
    glow=True,
    dashed=False,
    land_proj=None,
    handdrawn=False,
    edge_color=None,
):
    """Sprite for arbitrary lon/lat polygons (e.g. approximate historical territories)."""
    scale = clamp_scale(region, scale)
    wpx = max(8, int(round((region[2] - region[0]) * scale)))
    hpx = max(8, int(round((region[3] - region[1]) * scale)))
    region = (region[0], region[1], region[0] + wpx / scale, region[1] + hpx / scale)
    lw = max(0.8, out_h / 1080.0)
    fig, canvas, ax = _fig(wpx, hpx, region, (0, 0, 0, 0))
    fig.patch.set_alpha(0)
    polys = []
    for i, pl in enumerate(lonlat_polys):
        a = _wobble(pl, seed=i + 3) if handdrawn else np.asarray(pl, dtype=np.float64)
        x, y = merc(a[:, 0], a[:, 1])
        polys.append(np.column_stack([x, y]))
    if glow:
        for w, a in ((14, 0.05), (8, 0.09)):
            ax.add_collection(LineCollection(polys, colors=[S.mpl(color, a)], linewidths=w * lw, joinstyle="round"))
    ax.add_collection(PolyCollection(polys, facecolors=[S.mpl(color, fill_alpha)], edgecolors="none"))
    ec = edge_color or (tuple(int(c * 0.62) for c in color) if handdrawn else color)
    ax.add_collection(
        LineCollection(
            polys,
            colors=[S.mpl(ec, 0.95)],
            linewidths=(2.8 if handdrawn else 2.2) * lw,
            linestyles=(0, (6, 4)) if dashed else "solid",
            joinstyle="round",
        )
    )
    img = _to_image(canvas, "RGBA")
    fig.clear()
    if land_proj is not None:  # territories stop at the coastline
        f2, c2, ax2 = _fig(wpx, hpx, region, (0, 0, 0, 1))
        land = [
            r + np.array([s_, 0])
            for d in land_proj.country.values()
            for s_ in _shifts(region)
            if _visible(d["bbox"], region, s_)
            for outer, r in d["rings"]
            if outer
        ]
        ax2.add_collection(PolyCollection(land, facecolors=[(1, 1, 1, 1)], edgecolors=[(1, 1, 1, 1)], linewidths=1.5 * lw))
        mask = _to_image(c2, "RGB").convert("L")
        f2.clear()
        from PIL import ImageChops

        img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return WorldSprite(img, region, scale)
