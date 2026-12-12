"""Procedural 3D globe (orthographic projection) rendered with Pillow + numpy - no GPU needed."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import style as S


class Globe:
    def __init__(self, world, W, H):
        self.W, self.H = W, H
        self.rings = []  # (a3, lon/lat radians array)
        for c in world.coarse.values():
            for pl in c.polys:
                r = pl[0]
                self.rings.append((c.a3, np.radians(r)))
        self.grat = []
        for lon in range(-180, 180, 20):
            lat = np.radians(np.linspace(-90, 90, 90))
            self.grat.append(np.column_stack([np.full_like(lat, math.radians(lon)), lat]))
        for lat in range(-60, 61, 20):
            lon = np.radians(np.linspace(-180, 180, 180))
            self.grat.append(np.column_stack([lon, np.full_like(lon, math.radians(lat))]))
        self._shade_src = self._make_shading(1024)
        self._stars = self._make_stars()

    def _make_stars(self):
        rng = np.random.default_rng(3)
        img = Image.new("RGB", (self.W, self.H), S.OCEAN_BOTTOM)
        # deep-space vertical gradient
        g = np.linspace(0, 1, self.H)[:, None]
        top, bot = np.array((10, 18, 34)), np.array((2, 5, 12))
        arr = (top * (1 - g) + bot * g)[:, None, :].repeat(self.W, axis=1)
        img = Image.fromarray(arr.astype(np.uint8), "RGB")
        d = ImageDraw.Draw(img)
        for _ in range(int(self.W * self.H / 5000)):
            x, y = rng.integers(0, self.W), rng.integers(0, self.H)
            b = int(rng.uniform(60, 200))
            r = rng.choice([0, 0, 0, 1])
            d.ellipse((x - r, y - r, x + r, y + r), fill=(b, b, min(255, b + 20)))
        return img

    def _make_shading(self, n):
        y, x = np.mgrid[-1 : 1 : complex(n), -1 : 1 : complex(n)]
        r2 = x * x + y * y
        inside = r2 <= 1
        z = np.sqrt(np.clip(1 - r2, 0, 1))
        light = np.array([-0.45, -0.55, 0.70])
        light /= np.linalg.norm(light)
        lam = np.clip(x * light[0] + y * light[1] + z * light[2], 0, 1)
        dark = (1 - (0.25 + 0.75 * lam)) * 200
        rim = np.clip((r2 - 0.75) / 0.25, 0, 1) ** 2 * 120
        a = np.where(inside, np.clip(dark + rim * 0.3, 0, 235), 0)
        spec = np.where(inside, np.clip(lam, 0, 1) ** 18 * 70, 0)
        rgba = np.zeros((n, n, 4), np.uint8)
        rgba[..., 0] = np.clip(spec, 0, 255)
        rgba[..., 1] = np.clip(spec + 4, 0, 255)
        rgba[..., 2] = np.clip(spec + 10, 0, 255)
        rgba[..., 3] = np.clip(np.maximum(a, spec), 0, 255)
        return Image.fromarray(rgba, "RGBA")

    def _project(self, ll, lon0, lat0, R, cx, cy):
        lon, lat = ll[:, 0], ll[:, 1]
        cl = np.cos(lat)
        x = cl * np.sin(lon - lon0)
        y = math.cos(lat0) * np.sin(lat) - math.sin(lat0) * cl * np.cos(lon - lon0)
        z = math.sin(lat0) * np.sin(lat) + math.cos(lat0) * cl * np.cos(lon - lon0)
        back = z < 0
        if back.any():  # push hidden points to the horizon (cheap clipping)
            n = np.hypot(x[back], y[back]) + 1e-9
            x = x.copy()
            y = y.copy()
            x[back] /= n
            y[back] /= n
        return np.column_stack([cx + x * R, cy - y * R]), z

    def render(self, lon0, lat0, R, cx=None, cy=None, highlight=None, hl_alpha=0.0, ss=2, bg=True):
        """Return an RGBA frame with the globe centred on (lon0, lat0) degrees, radius R pixels."""
        W, H = self.W, self.H
        cx = W / 2 if cx is None else cx
        cy = H / 2 if cy is None else cy
        lon0r, lat0r = math.radians(lon0), math.radians(lat0)
        frame = (self._stars.copy() if bg else Image.new("RGB", (W, H), (0, 0, 0))).convert("RGBA")
        # atmosphere glow
        glow_r = R * 1.08
        if glow_r < 4000:
            gl = Image.new("L", (W, H), 0)
            gd = ImageDraw.Draw(gl)
            gd.ellipse((cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r), fill=120)
            gl = gl.filter(ImageFilter.GaussianBlur(max(4, R * 0.06)))
            frame.alpha_composite(
                Image.merge("RGBA", (Image.new("L", (W, H), 70), Image.new("L", (W, H), 150), Image.new("L", (W, H), 230), gl))
            )
        # supersampled vector drawing, only over the on-screen part of the globe
        bx0, by0 = max(0, int(cx - R - 2)), max(0, int(cy - R - 2))
        bx1, by1 = min(W, int(cx + R + 3)), min(H, int(cy + R + 3))
        if bx1 <= bx0 or by1 <= by0:
            return frame
        bw, bh = bx1 - bx0, by1 - by0
        canvas = Image.new("RGBA", (bw * ss, bh * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        ocx, ocy = (cx - bx0) * ss, (cy - by0) * ss
        Rs = R * ss
        d.ellipse((ocx - Rs, ocy - Rs, ocx + Rs, ocy + Rs), fill=S.rgba(S.OCEAN, 255))
        for g in self.grat:
            p, z = self._project(g, lon0r, lat0r, Rs, ocx, ocy)
            vis = z > 0.02
            if vis.sum() < 2:
                continue
            seg = []
            for pt, v in zip(p, vis):
                if v:
                    seg.append(tuple(pt))
                elif len(seg) > 1:
                    d.line(seg, fill=S.rgba(S.GRATICULE, 255), width=max(1, ss))
                    seg = []
                else:
                    seg = []
            if len(seg) > 1:
                d.line(seg, fill=S.rgba(S.GRATICULE, 255), width=max(1, ss))
        hl = set(highlight or [])
        for a3, ring in self.rings:
            p, z = self._project(ring, lon0r, lat0r, Rs, ocx, ocy)
            if (z > 0).sum() < 2:
                continue
            pts = [tuple(q) for q in p]
            col = S.LAND
            if a3 in hl and hl_alpha > 0:
                col = tuple(int(S.LAND[i] * (1 - hl_alpha * 0.8) + S.ACCENT[i] * hl_alpha * 0.8) for i in range(3))
            d.polygon(pts, fill=S.rgba(col), outline=None)
        for a3, ring in self.rings:
            p, z = self._project(ring, lon0r, lat0r, Rs, ocx, ocy)
            vis = z > 0
            if vis.sum() < 2:
                continue
            seg = [tuple(q) for q, v in zip(p, vis) if v]
            c = S.ACCENT if (a3 in hl and hl_alpha > 0.2) else S.BORDER
            d.line(seg, fill=S.rgba(c, 220), width=max(1, int(ss * (1.6 if c == S.ACCENT else 0.8))))
        small = canvas.reduce(ss) if ss > 1 else canvas
        # sphere shading (pre-rendered, scaled to the radius)
        sh = self._shade_src
        src = (
            (bx0 - (cx - R)) / (2 * R) * sh.width,
            (by0 - (cy - R)) / (2 * R) * sh.height,
            (bx1 - (cx - R)) / (2 * R) * sh.width,
            (by1 - (cy - R)) / (2 * R) * sh.height,
        )
        shade = sh.transform((bw, bh), Image.Transform.EXTENT, src, Image.Resampling.BILINEAR)
        small.alpha_composite(Image.composite(shade, Image.new("RGBA", (bw, bh), (0, 0, 0, 0)), small.getchannel("A")))
        frame.alpha_composite(small, (bx0, by0))
        return frame
