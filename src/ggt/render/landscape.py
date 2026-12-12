"""Procedural, illustrative historical environments (parallax silhouettes) - no photos, no AI images.

Everything is drawn from simple shapes so it is original artwork. These scenes are *illustrative*
(atmosphere), not reconstructions of specific buildings or events.
"""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def _grad(W, H, stops):
    """Vertical gradient. stops: [(pos 0..1, (r,g,b)), ...]"""
    y = np.linspace(0, 1, H)
    pos = [p for p, _ in stops]
    cols = np.stack([np.interp(y, pos, [c[i] for _, c in stops]) for i in range(3)], axis=1)
    arr = np.repeat(cols[:, None, :], W, axis=1).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _ridge(W, H, base, amp, freqs, seed, jag=0.0):
    rng = np.random.default_rng(seed)
    x = np.arange(W)
    y = np.full(W, float(base))
    for f in freqs:
        ph = rng.uniform(0, 6.28)
        y += amp * np.sin(x / W * 2 * np.pi * f + ph) / (1 + freqs.index(f))
    if jag:
        y += np.cumsum(rng.normal(0, jag, W))
        y -= np.linspace(0, y[-1] - y[0], W) * 0  # keep drift
    return y


def _layer_from_profile(W, H, ys, color, alpha=255):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pts = [(0, H)] + [(int(x), float(y)) for x, y in zip(range(W), ys)] + [(W, H)]
    d.polygon(pts, fill=color + (alpha,))
    return img


def _palm(d, x, y, h, color):
    """Date palm silhouette: slightly curved trunk + drooping tapered fronds."""
    pts = []
    for i in range(14):
        t = i / 13
        pts.append((x + math.sin(t * 1.4) * h * 0.07, y - t * h))
    for i in range(len(pts) - 1):
        d.line([pts[i], pts[i + 1]], fill=color, width=max(2, int(h * 0.045 * (1.15 - 0.5 * i / 13))))
    tx, ty = pts[-1]
    L = h * 0.38
    for a in (-10, 20, 55, 90, 125, 160, 190, 230, 310):
        ang = math.radians(a)
        dirx, up = math.cos(ang), math.sin(ang)
        upper, lower = [], []
        for j in range(9):
            u = j / 8
            px = tx + dirx * L * u
            py = ty - up * L * 0.45 * u + (L * 0.55) * u * u  # droop
            w = h * 0.03 * (1 - u) + 0.8
            upper.append((px, py - w))
            lower.append((px, py + w))
        d.polygon(upper + lower[::-1], fill=color)
    d.ellipse((tx - h * 0.03, ty - h * 0.02, tx + h * 0.03, ty + h * 0.04), fill=color)


def _camel(d, x, y, s, color, phase=0.0):
    # stylised camel with rider, legs animated by phase
    body = [
        (x - 1.0 * s, y - 1.0 * s),
        (x - 0.6 * s, y - 1.45 * s),
        (x - 0.2 * s, y - 1.25 * s),
        (x + 0.1 * s, y - 1.5 * s),
        (x + 0.55 * s, y - 1.2 * s),
        (x + 0.7 * s, y - 1.0 * s),
        (x - 1.0 * s, y - 0.95 * s),
    ]
    d.polygon(body, fill=color)
    d.line([(x + 0.6 * s, y - 1.1 * s), (x + 0.95 * s, y - 1.6 * s), (x + 1.15 * s, y - 1.55 * s)], fill=color, width=max(2, int(0.18 * s)))
    for i, lx in enumerate((-0.8, -0.55, 0.35, 0.6)):
        sw = math.sin(phase + i * 1.7) * 0.18 * s
        d.line([(x + lx * s, y - 1.0 * s), (x + lx * s + sw, y)], fill=color, width=max(2, int(0.1 * s)))
    # rider with spear / banner
    d.polygon(
        [(x - 0.3 * s, y - 1.45 * s), (x - 0.05 * s, y - 1.45 * s), (x - 0.12 * s, y - 2.05 * s), (x - 0.25 * s, y - 2.05 * s)], fill=color
    )
    d.ellipse((x - 0.29 * s, y - 2.32 * s, x - 0.07 * s, y - 2.06 * s), fill=color)
    d.line([(x - 0.05 * s, y - 1.6 * s), (x + 0.15 * s, y - 2.9 * s)], fill=color, width=max(1, int(0.06 * s)))


def _fortress(d, x, base, w, h, color):
    """Generic rammed-earth fortified enclosure with square towers and crenellations (Maghrebi style, illustrative)."""
    d.rectangle((x, base - h, x + w, base), fill=color)
    tw = w * 0.1
    for tx in np.linspace(x - tw * 0.2, x + w - tw * 0.8, 6):
        d.rectangle((tx, base - h * 1.35, tx + tw, base), fill=color)
        for k in range(3):
            cx = tx + k * tw / 2.5
            d.rectangle((cx, base - h * 1.45, cx + tw / 5, base - h * 1.35), fill=color)
    for cx in np.arange(x, x + w, w / 40):
        d.rectangle((cx, base - h * 1.08, cx + w / 90, base - h), fill=color)
    # gate: horseshoe arch (darker cut-out)
    gx, gw = x + w * 0.46, w * 0.08
    d.rectangle((gx, base - h * 0.55, gx + gw, base), fill=(0, 0, 0, 0))
    d.ellipse((gx - gw * 0.12, base - h * 0.78, gx + gw * 1.12, base - h * 0.4), fill=(0, 0, 0, 0))


class Landscape:
    """A set of RGBA layers with parallax factors; render(t) pans the camera."""

    def __init__(self, kind, W, H, seed=3):
        self.W, self.H, self.kind = W, H, kind
        self.pw = int(W * 1.25)  # extra width for panning
        self.layers = []  # (img, parallax, anim)
        self.stars = None
        getattr(self, "_" + kind)(seed)

    # ---------------------------------------------------------------- scenes
    def _desert_night(self, seed):
        H, pw = self.H, self.pw
        sky = _grad(pw, H, [(0, (6, 10, 26)), (0.55, (18, 30, 58)), (0.72, (58, 52, 70)), (1, (30, 24, 30))])
        rng = np.random.default_rng(seed)
        self.stars = [
            (rng.uniform(0, pw), rng.uniform(0, H * 0.6), rng.uniform(0.4, 1.6), rng.uniform(0, 6.28)) for _ in range(int(pw * H / 3500))
        ]
        self.layers.append((sky.convert("RGBA"), 0.05, None))
        moon = Image.new("RGBA", (pw, H), (0, 0, 0, 0))
        md = ImageDraw.Draw(moon)
        mx, my, mr = pw * 0.72, H * 0.2, H * 0.045
        md.ellipse((mx - mr * 3, my - mr * 3, mx + mr * 3, my + mr * 3), fill=(200, 210, 255, 40))
        moon = moon.filter(ImageFilter.GaussianBlur(H * 0.03))
        md = ImageDraw.Draw(moon)
        md.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(236, 232, 214, 255))
        md.ellipse((mx - mr * 0.55, my - mr * 1.1, mx + mr * 1.3, my + mr * 0.8), fill=(0, 0, 0, 0))
        self.layers.append((moon.filter(ImageFilter.GaussianBlur(1)), 0.08, None))
        for base, amp, col, par, sd in (
            (0.70, 0.035, (48, 40, 52), 0.2, 1),
            (0.78, 0.04, (36, 30, 38), 0.45, 2),
            (0.88, 0.05, (20, 17, 22), 0.85, 3),
        ):
            ys = _ridge(pw, H, H * base, H * amp, [1, 2.3, 4.1], seed + sd)
            self.layers.append((_layer_from_profile(pw, H, ys, col), par, None))
        self.layers.append((None, 0.6, "caravan"))

    def _atlas_dusk(self, seed):
        H, pw = self.H, self.pw
        sky = _grad(pw, H, [(0, (30, 26, 58)), (0.35, (120, 70, 80)), (0.6, (232, 140, 72)), (0.75, (250, 196, 120)), (1, (90, 50, 40))])
        self.layers.append((sky.convert("RGBA"), 0.04, None))
        sun = Image.new("RGBA", (pw, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sun)
        sx, sy, sr = pw * 0.36, H * 0.6, H * 0.07
        sd.ellipse((sx - sr * 4, sy - sr * 4, sx + sr * 4, sy + sr * 4), fill=(255, 200, 130, 90))
        sun = sun.filter(ImageFilter.GaussianBlur(H * 0.06))
        ImageDraw.Draw(sun).ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 228, 176, 255))
        self.layers.append((sun.filter(ImageFilter.GaussianBlur(2)), 0.06, None))
        # High Atlas: jagged ridges with lighter snowy tops
        ys = _ridge(pw, H, H * 0.52, H * 0.07, [1.2, 3.1, 7.3, 13.0], seed + 4)
        mt = _layer_from_profile(pw, H, ys, (86, 70, 92))
        md = ImageDraw.Draw(mt)
        for x in range(0, pw, 3):
            if ys[x] < H * 0.465:
                depth = (H * 0.465 - ys[x]) * 0.6
                md.line([(x, ys[x]), (x, ys[x] + depth)], fill=(214, 206, 222, 120), width=3)
        self.layers.append((mt, 0.12, None))
        ys2 = _ridge(pw, H, H * 0.64, H * 0.03, [2, 5], seed + 5)
        self.layers.append((_layer_from_profile(pw, H, ys2, (70, 44, 46)), 0.25, None))
        # plain with fortress + palm grove
        mid = _layer_from_profile(pw, H, np.full(pw, H * 0.74), (48, 30, 30))
        d = ImageDraw.Draw(mid)
        _fortress(d, pw * 0.48, H * 0.75, pw * 0.22, H * 0.06, (40, 24, 26, 255))
        rng = np.random.default_rng(seed)
        for _ in range(26):
            x = rng.uniform(0, pw)
            if pw * 0.46 < x < pw * 0.72:
                continue
            _palm(d, x, H * 0.76, H * rng.uniform(0.1, 0.17), (30, 18, 20, 255))
        self.layers.append((mid, 0.45, None))
        fg = _layer_from_profile(pw, H, _ridge(pw, H, H * 0.9, H * 0.02, [1.5, 3], seed + 6), (18, 11, 12))
        fd = ImageDraw.Draw(fg)
        for x in np.linspace(pw * 0.05, pw * 0.95, 7):
            _palm(fd, x + rng.uniform(-60, 60), H * 0.96, H * rng.uniform(0.26, 0.34), (14, 9, 10, 255))
        self.layers.append((fg, 0.9, None))

    def _strait(self, seed):
        H, pw = self.H, self.pw
        sky = _grad(pw, H, [(0, (40, 58, 92)), (0.45, (170, 150, 150)), (0.56, (236, 196, 150)), (1, (20, 40, 60))])
        self.layers.append((sky.convert("RGBA"), 0.03, None))
        far = _layer_from_profile(pw, H, _ridge(pw, H, H * 0.53, H * 0.025, [1, 3, 6], seed + 7), (92, 92, 118))
        self.layers.append((far, 0.1, None))
        sea = Image.new("RGBA", (pw, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sea)
        sd.rectangle((0, H * 0.56, pw, H), fill=(26, 52, 74, 255))
        self.layers.append((sea, 0.2, None))
        self.layers.append((None, 0.5, "waves"))
        self.layers.append((None, 0.6, "ships"))

    def _arches(self, seed):
        """Horseshoe arches with alternating voussoirs, a motif of Andalusi architecture (illustrative)."""
        W, H, pw = self.W, self.H, self.pw
        sky = _grad(pw, H, [(0, (16, 18, 36)), (0.6, (64, 48, 70)), (1, (120, 80, 70))])
        self.layers.append((sky.convert("RGBA"), 0.05, None))
        lay = Image.new("RGBA", (pw, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        aw = W * 0.2
        for i in range(int(pw / aw) + 2):
            x0 = i * aw
            d.rectangle((x0, H * 0.05, x0 + aw, H), fill=(24, 16, 16, 255))
            cx, top, r = x0 + aw / 2, H * 0.32, aw * 0.36
            # voussoirs (alternating red/cream)
            for k in range(18):
                a0, a1 = 160 + k * 12.2, 160 + (k + 1) * 12.2
                col = (150, 60, 44, 255) if k % 2 else (214, 190, 150, 255)
                d.pieslice((cx - r * 1.28, top - r * 1.28, cx + r * 1.28, top + r * 1.28), a0, a1, fill=col)
            d.ellipse((cx - r, top - r, cx + r, top + r), fill=(0, 0, 0, 0))
            d.rectangle((cx - r * 0.86, top, cx + r * 0.86, H), fill=(0, 0, 0, 0))
            d.rectangle((x0 + aw * 0.02, H * 0.7, x0 + aw * 0.1, H), fill=(36, 24, 22, 255))
        self.layers.append((lay, 0.6, None))

    def _battle_dawn(self, seed):
        H, pw = self.H, self.pw
        sky = _grad(pw, H, [(0, (40, 44, 64)), (0.5, (170, 120, 96)), (0.62, (232, 172, 110)), (1, (60, 46, 40))])
        self.layers.append((sky.convert("RGBA"), 0.04, None))
        hills = _layer_from_profile(pw, H, _ridge(pw, H, H * 0.6, H * 0.03, [1, 2.5, 5], seed + 9), (96, 72, 70))
        self.layers.append((hills, 0.15, None))
        dust = Image.new("RGBA", (pw, H), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dust)
        for i in range(40):
            x = (i * 97.3) % pw
            dd.ellipse((x - 140, H * 0.6, x + 140, H * 0.74), fill=(210, 170, 130, 26))
        self.layers.append((dust.filter(ImageFilter.GaussianBlur(30)), 0.3, None))
        ground = _layer_from_profile(pw, H, np.full(pw, H * 0.72), (54, 40, 36))
        gd = ImageDraw.Draw(ground)
        # two distant lines of banners/spears (illustrative, no specific depiction)
        for side, x0, x1, col in ((0, 0.05, 0.42, (30, 22, 22, 255)), (1, 0.58, 0.95, (30, 22, 22, 255))):
            for x in np.linspace(pw * x0, pw * x1, 60):
                h = H * (0.03 + 0.01 * math.sin(x))
                gd.line([(x, H * 0.72), (x, H * 0.72 - h * 2.2)], fill=col, width=2)
                if int(x) % 5 == 0:
                    gd.polygon([(x, H * 0.72 - h * 2.2), (x + 18, H * 0.72 - h * 2.0), (x, H * 0.72 - h * 1.8)], fill=col)
            gd.rectangle((pw * x0, H * 0.715, pw * x1, H * 0.735), fill=col)
        self.layers.append((ground, 0.5, None))
        fg = _layer_from_profile(pw, H, _ridge(pw, H, H * 0.9, H * 0.02, [1.3, 2.7], seed + 10), (24, 18, 16))
        self.layers.append((fg, 0.9, None))

    # ---------------------------------------------------------------- frame
    def render(self, t, dur, pan=1.0, zoom=0.04):
        W, H, pw = self.W, self.H, self.pw
        k = t / max(0.001, dur)
        frame = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        for img, par, anim in self.layers:
            off = (pw - W) * (0.15 + 0.7 * k * pan) * par
            if anim == "caravan":
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d = ImageDraw.Draw(lay)
                s = H * 0.045
                for i in range(7):
                    x = W * 0.12 + i * s * 2.6 + t * s * 0.55 - off * 0.2
                    _camel(d, x, H * 0.805 + math.sin(i) * 3, s, (10, 8, 12, 255), phase=t * 4 + i)
                frame.alpha_composite(lay)
                continue
            if anim == "waves":
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d = ImageDraw.Draw(lay)
                rng = np.random.default_rng(11)
                for r in range(16):
                    y = H * (0.575 + r * r * 0.0017)
                    gap = 90 + r * 25
                    for x0 in range(-400, W + 400, gap):
                        xx = x0 + rng.uniform(0, gap) + (t * (8 + r * 3)) % gap
                        ln = rng.uniform(20, 60) * (1 + r * 0.15)
                        d.line([(xx, y), (xx + ln, y)], fill=(210, 220, 230, 18 + r * 4), width=1 + r // 6)
                frame.alpha_composite(lay)
                continue
            if anim == "ships":
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d = ImageDraw.Draw(lay)
                for i, (x0, y0, sc) in enumerate(((0.15, 0.62, 1.0), (0.38, 0.6, 0.7), (0.55, 0.66, 1.25), (0.75, 0.59, 0.55))):
                    x = W * x0 + t * 14 * sc
                    y = H * y0 + math.sin(t * 1.3 + i) * 3
                    s = H * 0.05 * sc
                    d.polygon(
                        [(x - 1.6 * s, y), (x + 1.6 * s, y), (x + 1.1 * s, y + 0.45 * s), (x - 1.1 * s, y + 0.45 * s)],
                        fill=(14, 14, 20, 255),
                    )
                    d.line([(x, y), (x, y - 2.2 * s)], fill=(14, 14, 20, 255), width=max(2, int(s * 0.08)))
                    d.polygon(
                        [(x, y - 2.1 * s), (x + 1.4 * s, y - 0.4 * s), (x - 0.2 * s, y - 0.3 * s)], fill=(34, 30, 36, 255)
                    )  # lateen sail
                frame.alpha_composite(lay)
                continue
            crop = img.crop((int(off), 0, int(off) + W, H))
            frame.alpha_composite(crop)
            if self.stars is not None and par == 0.05:
                d = ImageDraw.Draw(frame)
                for sx, sy, r, ph in self.stars:
                    x = sx - off
                    if 0 <= x < W:
                        b = int(150 + 100 * math.sin(t * 2 + ph))
                        d.ellipse((x - r, sy - r, x + r, sy + r), fill=(b, b, min(255, b + 30), 255))
        if zoom:
            z = 1 + zoom * k
            if z > 1.0005:
                cw, ch = W / z, H / z
                frame = frame.resize((W, H), Image.Resampling.BILINEAR, box=((W - cw) / 2, (H - ch) / 2, (W + cw) / 2, (H + ch) / 2))
        return frame
