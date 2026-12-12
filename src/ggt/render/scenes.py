"""Frame-by-frame scene renderer. Each scene is encoded to its own MP4 segment (low memory)."""

import math
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageChops

from .. import config
from ..geo import merc
from ..util import ease_in_out_cubic, ease_out_cubic, lerp, log
from . import style as S
from . import overlays as O
from .basemap import render_base, render_highlight, render_lines, SpriteCache, clamp_scale
from .globe import Globe


class Camera:
    def __init__(self, cx, cy, w, W, H):
        self.cx, self.cy, self.w, self.W, self.H = cx, cy, w, W, H
        self.scale = W / w

    def to_screen(self, x, y):
        return (x - self.cx) * self.scale + self.W / 2, (y - self.cy) * self.scale + self.H / 2

    def to_world(self, sx, sy):
        return (sx - self.W / 2) / self.scale + self.cx, (sy - self.H / 2) / self.scale + self.cy

    def world_rect(self):
        x0, y0 = self.to_world(0, 0)
        x1, y1 = self.to_world(self.W, self.H)
        return x0, y0, x1, y1

    def lonlat(self, lon, lat):
        x, y = merc(lon, lat)
        return self.to_screen(float(x), float(y))


def _catmull(p0, p1, p2, p3, u):
    return 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u**3)


def cam_path(spec, t):
    """Fly-to with zoom-out arc, then a slow cinematic drift. Or a smooth key-framed path (cam.keys)."""
    c = spec["cam"]
    if c.get("keys"):  # [[t, cx, cy, w], ...] -> Catmull-Rom through the keys (log-space zoom)
        K = c["keys"]
        if t <= K[0][0]:
            return K[0][1], K[0][2], K[0][3]
        if t >= K[-1][0]:
            return K[-1][1], K[-1][2], K[-1][3]
        i = max(j for j in range(len(K) - 1) if K[j][0] <= t)
        a, b = K[max(0, i - 1)], K[i]
        c2, d2 = K[i + 1], K[min(len(K) - 1, i + 2)]
        u = (t - b[0]) / max(1e-6, c2[0] - b[0])
        x = _catmull(a[1], b[1], c2[1], d2[1], u)
        y = _catmull(a[2], b[2], c2[2], d2[2], u)
        w = math.exp(_catmull(*(math.log(k[3]) for k in (a, b, c2, d2)), u))
        return x, y, w
    (x0, y0, w0), (x1, y1, w1) = c["from"], c["to"]
    move = max(0.001, c.get("move", 1.5))
    if t < move:
        k = ease_in_out_cubic(t / move)
        dist = math.hypot(x1 - x0, y1 - y0)
        peak = max(w0, w1, dist * 1.25) if dist > max(w0, w1) * 0.9 else max(w0, w1)
        lw = lerp(math.log(w0), math.log(w1), k)
        bump = (math.log(peak) - max(math.log(w0), math.log(w1))) * 4 * k * (1 - k)
        return lerp(x0, x1, k), lerp(y0, y1, k), math.exp(lw + max(0, bump))
    rest = max(0.001, spec["duration"] - move)
    k = (t - move) / rest
    drift = c.get("drift", 0.05)
    pan = c.get("pan", (0.0, 0.0))
    return x1 + pan[0] * w1 * k, y1 + pan[1] * w1 * k, w1 * (1 - drift * ease_in_out_cubic(k))


class Encoder:
    def __init__(self, path, W, H, fps=config.FPS, crf=20, preset="veryfast"):
        ff = config.ffmpeg()
        if not ff:
            raise RuntimeError("FFmpeg not found. Run setup.bat.")
        self.p = subprocess.Popen(
            [
                ff,
                "-y",
                "-loglevel",
                "error",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgba",
                "-s",
                f"{W}x{H}",
                "-r",
                str(fps),
                "-i",
                "-",
                "-c:v",
                "libx264",
                "-preset",
                preset,
                "-crf",
                str(crf),
                "-pix_fmt",
                "yuv420p",
                "-g",
                str(fps * 2),
                "-movflags",
                "+faststart",
                str(path),
            ],
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def write(self, img):
        self.p.stdin.write(img.tobytes())

    def close(self):
        if getattr(self, "_closed", False):
            return
        self._closed = True
        self.p.stdin.close()
        err = self.p.stderr.read().decode(errors="replace")
        rc = self.p.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg encoding failed: {err[-800:]}")


class SceneRenderer:
    def __init__(self, world, proj, W, H, fps=config.FPS):
        self.world, self.proj, self.W, self.H, self.fps = world, proj, W, H, fps
        self.base_cache = SpriteCache(8)
        self.hl_cache = SpriteCache(24)
        self._globe = None
        self.u = H / 1080 if W >= H else W / 1080

    @property
    def globe(self):
        if self._globe is None:
            self._globe = Globe(self.world, self.W, self.H)
        return self._globe

    # ---------------------------------------------------------------- base map pyramid
    def _plan_levels(self, cams):
        s = np.array([c.scale for c in cams])
        smin = float(s.min())
        step = 1.6
        lv = np.ceil(np.log(np.maximum(s / smin, 1.0)) / math.log(step) - 1e-6).astype(int)
        levels = {}
        for k in sorted(set(lv.tolist())):
            idx = np.where(lv == k)[0]
            rects = np.array([cams[i].world_rect() for i in idx])
            x0, y0 = rects[:, 0].min(), rects[:, 1].min()
            x1, y1 = rects[:, 2].max(), rects[:, 3].max()
            px, py = (x1 - x0) * 0.03, (y1 - y0) * 0.03
            region = (x0 - px, y0 - py, x1 + px, y1 + py)
            scale = smin * step**k
            levels[k] = (region, scale)
        return lv, levels

    def _base(self, region, scale, theme=None):
        key = (tuple(round(v, 5) for v in region), int(scale), theme)
        if theme == "illustrated":
            from .illustrated import render_illustrated_base

            return self.base_cache.get(key, lambda: render_illustrated_base(self.proj, region, scale, out_h=min(self.W, self.H)))
        return self.base_cache.get(key, lambda: render_base(self.proj, region, scale, out_h=min(self.W, self.H), theme=theme))

    def _country_rect(self, a3s):
        xs0, ys0, xs1, ys1 = [], [], [], []
        for a in a3s:
            d = self.proj.country.get(a)
            if d:
                b = d["bbox"]
                xs0.append(b[0])
                ys0.append(b[1])
                xs1.append(b[2])
                ys1.append(b[3])
        if not xs0:
            return None
        return min(xs0), min(ys0), max(xs1), max(ys1)

    def _hl_sprite(self, a3s, color, view_union, smax, fill):
        r = self._country_rect(a3s)
        if r is None:
            return None
        pad = max(r[2] - r[0], r[3] - r[1]) * 0.08 + 0.002
        region = (
            max(r[0] - pad, view_union[0]),
            max(r[1] - pad, view_union[1]),
            min(r[2] + pad, view_union[2]),
            min(r[3] + pad, view_union[3]),
        )
        if region[0] >= region[2] or region[1] >= region[3]:
            return None
        key = (tuple(a3s), color, tuple(round(v, 4) for v in region), int(smax), fill)
        return self.hl_cache.get(
            key,
            lambda: render_highlight(self.proj, a3s, region, clamp_scale(region, smax), color, out_h=min(self.W, self.H), fill_alpha=fill),
        )

    # ---------------------------------------------------------------- render a scene
    def render(self, spec, out_path, prev_last=None, progress=None, clean_path=None):
        """Encode one scene. Returns its last frame WITHOUT subtitles (used for the next scene's cross-fade).

        clean_path: optionally also encode a copy without burned-in subtitles (same frames, one render)."""
        typ = spec["type"]
        N = spec["frames"]
        enc = Encoder(out_path, self.W, self.H, self.fps, crf=spec.get("crf", 20))
        enc_clean = Encoder(clean_path, self.W, self.H, self.fps, crf=spec.get("crf", 20)) if clean_path else None
        last = None
        try:
            if typ in ("globe", "outro"):
                gen = self._globe_frames(spec)
            elif typ == "landscape":
                gen = self._landscape_frames(spec)
            elif typ == "noir":
                from .noir import noir_frames

                gen = noir_frames(spec, self.W, self.H, self.fps)
            elif typ == "stage":
                from .stage import stage_frames

                gen = stage_frames(spec, self.W, self.H, self.fps)
            else:
                gen = self._map_frames(spec)
            n = 0
            for i, frame in enumerate(gen):
                t = i / self.fps
                self._screen_overlays(frame, spec, t, subs=False)
                fade = spec.get("fade_in", 0)
                if prev_last is not None and fade and i < fade:
                    frame = Image.blend(prev_last, frame, ease_in_out_cubic((i + 1) / (fade + 1)))
                fo = spec.get("fade_out_black", 0)
                if fo and i >= N - fo:
                    k = (N - i) / fo
                    frame = Image.blend(Image.new("RGBA", frame.size, (0, 0, 0, 255)), frame, max(0, k))
                if enc_clean:
                    enc_clean.write(frame)
                last = frame
                if spec.get("subs"):
                    frame = frame.copy()
                    self._subtitles(frame, spec, t)
                enc.write(frame)
                n += 1
                if progress and i % 15 == 0:
                    progress(i / N)
            if n != N:
                raise RuntimeError(f"scene {spec.get('id')} produced {n} frames, expected {N}")
        except BaseException:
            # never leave a truncated segment behind: the scene cache would otherwise reuse it on the next run
            for e, pth in ((enc, out_path), (enc_clean, clean_path)):
                if e:
                    try:
                        e.close()
                    except Exception:
                        pass
                if pth:
                    from pathlib import Path as _P

                    _P(pth).unlink(missing_ok=True)
            raise
        finally:
            enc.close()
            if enc_clean:
                enc_clean.close()
        return last

    # ---------------------------------------------------------------- map scenes
    def _map_frames(self, spec):
        W, H, fps, N = self.W, self.H, self.fps, spec["frames"]
        cams = [Camera(*cam_path(spec, i / fps), W, H) for i in range(N)]
        lv, levels = self._plan_levels(cams)
        rects = np.array([c.world_rect() for c in cams])
        union = (rects[:, 0].min(), rects[:, 1].min(), rects[:, 2].max(), rects[:, 3].max())
        smax = max(c.scale for c in cams)
        hls = []
        for h in spec.get("highlights", []):
            spr = self._hl_sprite(tuple(h["a3"]), tuple(h.get("color", S.ACCENT)), union, smax, h.get("fill", 0.42))
            if spr:
                hls.append((h, spr))
        lines = []
        for ln in spec.get("lines", []):
            wl = [self.proj.line_of(np.asarray(l)) for l in ln["lines"] if len(l) > 1]
            if not wl:
                log.info("Scene %s: line layer has no geometry - skipped", spec.get("id"))
                continue
            allp = np.vstack(wl)
            r = (allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max())
            pad = max(r[2] - r[0], r[3] - r[1]) * 0.05 + 0.001
            region = (max(r[0] - pad, union[0]), max(r[1] - pad, union[1]), min(r[2] + pad, union[2]), min(r[3] + pad, union[3]))
            if region[0] < region[2] and region[1] < region[3]:
                spr = render_lines(
                    wl, region, clamp_scale(region, smax), tuple(ln.get("color", S.RIVER)), ln.get("width", 3.0), out_h=min(W, H)
                )
                lines.append((ln, spr, wl))
        ts = spec.get("true_size")
        ts_data = self._prep_true_size(ts) if ts else None
        from .basemap import render_polys

        theme = spec.get("theme")
        regions = []
        for rg in spec.get("regions", []):
            allp = np.vstack([np.asarray(p) for p in rg["polys"]])
            x0, y1 = merc(allp[:, 0].min(), allp[:, 1].min())
            x1, y0 = merc(allp[:, 0].max(), allp[:, 1].max())
            pad = max(float(x1 - x0), float(y1 - y0)) * 0.05
            region = (
                max(float(x0) - pad, union[0]),
                max(float(y0) - pad, union[1]),
                min(float(x1) + pad, union[2]),
                min(float(y1) + pad, union[3]),
            )
            if region[0] < region[2] and region[1] < region[3]:
                spr = render_polys(
                    rg["polys"],
                    region,
                    clamp_scale(region, smax),
                    tuple(rg.get("color", S.ACCENT)),
                    out_h=min(W, H),
                    fill_alpha=rg.get("fill", 0.35),
                    dashed=rg.get("dashed", False),
                    land_proj=self.proj if rg.get("clip_land", True) else None,
                    handdrawn=rg.get("handdrawn", theme == "illustrated"),
                    edge_color=tuple(rg["edge"]) if rg.get("edge") else None,
                )
                regions.append((rg, spr))
        theme = spec.get("theme")
        vig = O.vignette(W, H)
        for i, cam in enumerate(cams):
            t = i / fps
            region, scale = levels[lv[i]]
            base = self._base(region, scale, theme)
            frame = Image.new("RGBA", (W, H), S.rgba(S.OCEAN))
            fr = frame.convert("RGB")
            base.draw(fr, cam)
            frame = fr.convert("RGBA")
            for h, spr in hls:
                a = _ramp(t, h.get("t_in", 0), h.get("t_out"), 0.6)
                if h.get("pulse"):
                    a *= 0.75 + 0.25 * math.sin(t * 3.0)
                spr.draw(frame, cam, a)
            for rg, spr in regions:
                a = _ramp(t, rg.get("t_in", 0), rg.get("t_out"), rg.get("fade", 1.2))
                spr.draw(frame, cam, a)
            for ln, spr, wl in lines:
                k = _clip01((t - ln.get("t0", 0)) / max(0.01, ln.get("t1", 2) - ln.get("t0", 0)))
                if k <= 0:
                    continue
                self._reveal(frame, cam, spr, wl, ease_in_out_cubic(k))
            if ts_data:
                self._draw_true_size(frame, cam, ts_data, t)
            dk = spec.get("darken", 0)
            if dk:
                a = dk * _ramp(t, spec.get("darken_t", 0.3), None, 0.8)
                frame.alpha_composite(Image.new("RGBA", (W, H), (2, 6, 14, int(255 * a))))
            if theme == "illustrated":
                from . import illustrated as IL

                frame = IL.apply_paper(frame)  # printed-on-parchment look under labels & characters
                self._routes(frame, cam, spec, t)
            else:
                frame.alpha_composite(vig)
            self._arrows(frame, cam, spec, t)
            self._units(frame, cam, spec, t)
            self._world_labels(frame, cam, spec, t)
            self._ink_labels(frame, cam, spec, t)
            self._characters(frame, cam, spec, t)
            yield frame

    def _reveal(self, frame, cam, spr, wl, k):
        layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        spr.draw(layer, cam, 1.0)
        mask = Image.new("L", frame.size, 0)
        d = ImageDraw.Draw(mask)
        width = int(28 * self.u)
        for l in wl:
            seg = np.diff(l, axis=0)
            dist = np.concatenate([[0], np.cumsum(np.hypot(seg[:, 0], seg[:, 1]))])
            total = dist[-1]
            if total <= 0:
                continue
            n = int(np.searchsorted(dist, total * k))
            pts = l[: max(n, 1) + 1]
            if len(pts) < 2:
                continue
            sp = [cam.to_screen(float(x), float(y)) for x, y in pts]
            d.line(sp, fill=255, width=width, joint="curve")
        a = ImageChops.multiply(layer.getchannel("A"), mask)
        layer.putalpha(a)
        frame.alpha_composite(layer)

    # ---------------------------------------------------------------- true-size comparison (sphere rotation)
    def _prep_true_size(self, ts):
        c = self.world.by_a3.get(ts["a3"])
        if not c:
            return None
        polys = [pl[0] for pl in c.polys if len(pl[0]) > 3]
        polys.sort(key=lambda r: -len(r))
        polys = polys[:6]
        src = np.radians(c.label)
        dst = np.radians(ts["to"])

        def vec(lon, lat):
            return np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])

        a, b = vec(*src), vec(*dst)
        axis = np.cross(a, b)
        n = np.linalg.norm(axis)
        ang = math.acos(max(-1, min(1, float(a @ b))))
        axis = axis / n if n > 1e-9 else np.array([0, 0, 1.0])
        xyz = []
        for r in polys:
            lon, lat = np.radians(r[:, 0]), np.radians(r[:, 1])
            xyz.append(np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)]))
        return {"xyz": xyz, "axis": axis, "angle": ang, "t0": ts.get("t0", 1.0), "t1": ts.get("t1", 3.5), "label": ts.get("label")}

    def _draw_true_size(self, frame, cam, d, t):
        k = ease_in_out_cubic(_clip01((t - d["t0"]) / max(0.01, d["t1"] - d["t0"])))
        th = d["angle"] * k
        ax = d["axis"]
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        R = np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * (K @ K)
        ss = 2
        layer = Image.new("RGBA", (self.W * ss, self.H * ss), (0, 0, 0, 0))
        dr = ImageDraw.Draw(layer)
        for p in d["xyz"]:
            q = p @ R.T
            lon = np.degrees(np.arctan2(q[:, 1], q[:, 0]))
            lat = np.degrees(np.arcsin(np.clip(q[:, 2], -1, 1)))
            x, y = merc(lon, lat)
            pts = [
                ((xx - cam.cx) * cam.scale * ss + self.W * ss / 2, (yy - cam.cy) * cam.scale * ss + self.H * ss / 2) for xx, yy in zip(x, y)
            ]
            dr.polygon(pts, fill=S.rgba(S.ACCENT, 120), outline=S.rgba((255, 222, 150), 255), width=int(3 * self.u * ss))
        frame.alpha_composite(layer.reduce(ss))

    # ---------------------------------------------------------------- labels anchored to the map
    def _world_labels(self, frame, cam, spec, t):
        u = self.u
        self._placed = []
        for lb in spec.get("labels", []):
            a = _ramp(t, lb.get("t_in", 0.3), lb.get("t_out"), 0.5)
            if a <= 0:
                continue
            size = {"big": 54, "med": 38, "small": 28}.get(lb.get("size", "med"), 38) * u
            ar = S.has_arabic(lb["text"])
            fname = (
                (S.FONT_AR_TITLE if lb.get("size") == "big" else S.FONT_AR_BODY)
                if ar
                else (S.FONT_HEAD if lb.get("size") == "big" else S.FONT_SEMI)
            )
            txt = lb["text"] if ar or not lb.get("upper", True) else lb["text"].upper()
            spr = O.text_sprite(
                txt, fname, int(size * (1.12 if ar else 1.0)), tuple(lb.get("color", S.TEXT)), tracking=0 if ar else int(size * 0.06)
            )
            x, y = cam.lonlat(*lb["lonlat"])
            rise = (1 - ease_out_cubic(min(1, (t - lb.get("t_in", 0.3)) / 0.5))) * 14 * u
            O.paste(frame, spr, x, y + rise, a)
        # every city dot is an obstacle for every label
        self._placed = []
        for cy in spec.get("cities", []):
            if t >= cy.get("t_in", 0.5):
                dx, dy = cam.lonlat(*cy["lonlat"])
                self._placed.append((dx - 9 * u, dy - 9 * u, dx + 9 * u, dy + 9 * u))
        for cy in sorted(spec.get("cities", []), key=lambda c: not c.get("capital")):
            a = _ramp(t, cy.get("t_in", 0.5), cy.get("t_out"), 0.4)
            if a <= 0:
                continue
            x, y = cam.lonlat(*cy["lonlat"])
            if not (-50 < x < self.W + 50 and -50 < y < self.H + 50):
                continue
            pop = ease_out_cubic(min(1, (t - cy.get("t_in", 0.5)) / 0.35))
            dot = O.star_sprite(int(9 * u), S.ACCENT) if cy.get("capital") else O.dot_sprite(int(6 * u), tuple(cy.get("dot", S.ACCENT2)))
            O.paste(frame, dot, x, y, a, scale=0.4 + 0.6 * pop)
            ar = S.has_arabic(cy["name"])
            name = O.text_sprite(
                cy["name"],
                S.FONT_AR_BODY if ar else S.FONT_LABEL,
                int((32 if cy.get("capital") else 27) * u * (1.15 if ar else 1)),
                tuple(cy.get("color", S.TEXT)),
            )
            side = cy.get("side", 1)
            placed_rects = getattr(self, "_placed", [])
            own = (x - 9 * u, y - 9 * u, x + 9 * u, y + 9 * u)
            placed_rects = [r for r in placed_rects if r != own]
            for sd in (side, -side):  # try preferred side, then the other; skip the label if both collide
                lx0 = x + sd * 16 * u - (0 if sd > 0 else name.width)
                rect = (lx0 + name.width * 0.12, y - name.height * 0.28, lx0 + name.width * 0.88, y + name.height * 0.28)
                if not any(rect[0] < r[2] and r[0] < rect[2] and rect[1] < r[3] and r[1] < rect[3] for r in placed_rects):
                    placed_rects.append(rect)
                    O.paste(frame, name, x + sd * 16 * u, y, a, anchor="lm" if sd > 0 else "rm")
                    break
            self._placed = placed_rects + [own]

    # ---------------------------------------------------------------- screen overlays
    def _subtitles(self, frame, spec, t):
        W, H = self.W, self.H
        for s0, s1, txt in spec.get("subs", []):
            if s0 <= t < s1:
                style = spec.get("sub_style", "dark")
                hi = -1
                if style == "cinema" and spec.get("karaoke", True):
                    words = txt.split()
                    # word being spoken, estimated from the share of characters already said
                    pos = (t - s0) / max(0.05, s1 - s0) * len(txt)
                    acc = 0
                    for hi, w in enumerate(words):
                        acc += len(w) + 1
                        if acc > pos:
                            break
                spr = O.subtitle_sprite(txt, W, H, style, hi)
                if style == "cinema" and t - s0 < 0.14:  # quick pop-in of each new caption
                    k = 0.9 + 0.1 * ((t - s0) / 0.14)
                    spr = spr.resize((max(1, int(spr.width * k)), max(1, int(spr.height * k))), Image.Resampling.BILINEAR)
                # Shorts: keep subtitles above the bottom UI (title/channel bar) -> bottom edge at 74% height
                O.paste(frame, spr, W / 2, H * spec.get("sub_y", 0.915 if W >= H else 0.74), 1.0, anchor="mb")
                break

    def _screen_overlays(self, frame, spec, t, subs=True):
        W, H, u = self.W, self.H, self.u
        portrait = H > W
        for c in spec.get("cards", []):
            a = _ramp(t, c.get("t_in", 0.4), c.get("t_out"), 0.45)
            if a <= 0:
                continue
            k = ease_out_cubic(min(1, (t - c.get("t_in", 0.4)) / 0.5))
            kind = c["kind"]
            if kind == "stat":
                img = O.stat_card(
                    W, H, c["label"], c["value"], (t - c.get("t_in", 0.4)) / 1.6, c.get("decimals", 0), tuple(c.get("color", S.ACCENT))
                )
                x = W - img.width - 70 * u if not portrait else (W - img.width) / 2
                y = (H * 0.18 if not portrait else H * 0.16) + c.get("slot", 0) * (img.height + 22 * u)
                O.paste(frame, img, x + (1 - k) * 40 * u, y, a, anchor="lt")
            elif kind == "bars":
                img = O.bar_chart(W, H, c["title"], c["items"], (t - c.get("t_in", 0.4)) / 2.2, c.get("highlight"))
                O.paste(frame, img, W / 2, H * 0.44 + (1 - k) * 30 * u, a)
            elif kind == "year":
                img = O.year_card(W, H, c["text"])
                O.paste(frame, img, 80 * u if not portrait else W / 2 - img.width / 2, H * 0.34 + (1 - k) * 20 * u, a, anchor="lt")
            elif kind == "callout":
                img = O.callout(W, H, c["text"])
                O.paste(frame, img, W - 70 * u if not portrait else W / 2, H * 0.70, a, anchor="rm" if not portrait else "mm")
            elif kind == "chapter":
                img = O.chapter_title(W, H, c["text"], c.get("number"))
                O.paste(frame, img, 90 * u if not portrait else W / 2 - img.width / 2, H * 0.12 + (1 - k) * 18 * u, a, anchor="lt")
            elif kind == "title":
                lines = O.wrap(c["text"], S.font(S.FONT_TITLE, int(84 * u)), W * 0.8)
                for j, ln in enumerate(lines[:3]):
                    spr = O.text_sprite(ln, S.FONT_TITLE, int(84 * u), S.TEXT)
                    O.paste(frame, spr, W / 2, H * 0.40 + (j - (len(lines[:3]) - 1) / 2) * 96 * u + (1 - k) * 20 * u, a)
                if c.get("kicker"):
                    spr = O.text_sprite(c["kicker"].upper(), S.FONT_LABEL, int(28 * u), S.ACCENT, tracking=int(6 * u))
                    O.paste(frame, spr, W / 2, H * 0.40 - (len(lines[:3]) / 2 + 0.6) * 96 * u, a)
            elif kind == "ar_title":
                O.ar_title(frame, c, t, a, k, W, H, u)
            elif kind == "ar_chapter":
                img = O.ar_chapter(W, H, c["text"], c.get("number"))
                O.paste(frame, img, W - 90 * u, H * 0.10 + (1 - k) * 18 * u, a, anchor="rt")
            elif kind == "note":
                spr = O.text_sprite(
                    c["text"], S.FONT_AR_LIGHT if S.has_arabic(c["text"]) else S.FONT_BODY, int(26 * u), (210, 200, 180), shadow=True
                )
                O.paste(frame, spr, 60 * u, H * 0.80, a * 0.85, anchor="lm")
            elif kind == "date_card":
                img = O.date_card(W, H, c["text"], c.get("sub"))
                O.paste(frame, img, 80 * u, H * 0.14 + (1 - k) * 20 * u, a, anchor="lt")
            elif kind == "cartouche":
                from . import illustrated as IL

                img = IL.cartouche(c["text"], c.get("sub"), W, H)
                O.paste(frame, img, W / 2, H * c.get("y", 0.06) + (1 - k) * -20 * u, a, anchor="mt")
            elif kind == "map_frame":
                from . import illustrated as IL

                frame.alpha_composite(IL.map_frame(W, H))
            elif kind == "compass":
                from . import illustrated as IL

                cx_, cy_ = c.get("xy", (0.92, 0.80) if not portrait else (0.13, 0.10))
                O.paste(frame, IL.compass_rose(int(c.get("size", 170) * u)), W * cx_, H * cy_, a)
            elif kind == "panel_text":
                from . import illustrated as IL

                img = IL.panel_text(c["text"], W, H, c.get("size", 76), c.get("max_w", 0.80), c.get("style", "parchment"))
                pop = 0.7 + 0.3 * ease_out_back(min(1, (t - c.get("t_in", 0)) / 0.45))
                O.paste(frame, img, W * c.get("x", 0.5), H * c.get("y", 0.3), a, scale=pop)
            elif kind == "subscribe":
                spr = O.text_sprite(c["text"], S.FONT_TITLE, int(64 * u), S.TEXT)
                O.paste(frame, spr, W / 2, H * 0.40, a)
                box = O.rounded_box(int(330 * u), int(78 * u), int(39 * u), S.rgba(S.ACCENT3))
                d = ImageDraw.Draw(box)
                f = S.font(S.FONT_HEAD, int(32 * u))
                d.text(((box.width - f.getlength("SUBSCRIBE")) / 2, int(18 * u)), "SUBSCRIBE", font=f, fill=(255, 255, 255, 255))
                O.paste(frame, box, W / 2, H * 0.56, a, scale=0.85 + 0.15 * k)
        if spec.get("letterbox"):
            bh = int(H * 0.075)
            d = ImageDraw.Draw(frame)
            d.rectangle((0, 0, W, bh), fill=(0, 0, 0, 255))
            d.rectangle((0, H - bh, W, H), fill=(0, 0, 0, 255))
        if subs:
            self._subtitles(frame, spec, t)

    # ---------------------------------------------------------------- animated arrows / routes (curved, with arrowhead)
    def _arrows(self, frame, cam, spec, t):
        arrows = spec.get("arrows")
        if not arrows:
            return
        ss = 2
        layer = None
        for ar in arrows:
            k = _clip01((t - ar.get("t0", 0)) / max(0.01, ar.get("t1", 2) - ar.get("t0", 0)))
            fade = _ramp(t, ar.get("t0", 0), ar.get("t_out"), 0.4)
            if k <= 0 or fade <= 0:
                continue
            k = ease_in_out_cubic(k)
            pts = [cam.lonlat(*p) for p in ar["points"]]
            path = _smooth_path(pts, ar.get("curve", 0.18))
            seg = np.hypot(*np.diff(path, axis=0).T)
            dist = np.concatenate([[0], np.cumsum(seg)])
            n = int(np.searchsorted(dist, dist[-1] * k))
            vis = path[: max(2, n + 1)]
            if layer is None:
                layer = Image.new("RGBA", (self.W * ss, self.H * ss), (0, 0, 0, 0))
                d = ImageDraw.Draw(layer)
            col = tuple(ar.get("color", S.ACCENT))
            wdt = ar.get("width", 7) * self.u * ss
            sp = [(float(x) * ss, float(y) * ss) for x, y in vis]
            d.line(sp, fill=col + (int(60 * fade),), width=int(wdt * 2.6), joint="curve")
            if ar.get("dashed"):
                for i in range(0, len(sp) - 1, 2):
                    d.line(sp[i : i + 2], fill=col + (int(255 * fade),), width=int(wdt))
            else:
                d.line(sp, fill=col + (int(255 * fade),), width=int(wdt), joint="curve")
            (x1, y1), (x0, y0) = vis[-1], vis[-2] if len(vis) > 1 else (vis[-1][0] - 1, vis[-1][1])
            ang = math.atan2(y1 - y0, x1 - x0)
            L = wdt * 3.2 / ss
            head = [
                (x1 + math.cos(ang) * L * 0.6, y1 + math.sin(ang) * L * 0.6),
                (x1 + math.cos(ang + 2.5) * L, y1 + math.sin(ang + 2.5) * L),
                (x1 + math.cos(ang - 2.5) * L, y1 + math.sin(ang - 2.5) * L),
            ]
            d.polygon([(x * ss, y * ss) for x, y in head], fill=col + (int(255 * fade),))
        if layer is not None:
            frame.alpha_composite(layer.reduce(ss))

    # ---------------------------------------------------------------- illustrated-theme elements
    def _routes(self, frame, cam, spec, t):
        from . import illustrated as IL

        self._route_tips = {}
        for i, rt in enumerate(spec.get("routes", [])):
            k = _clip01((t - rt.get("t0", 0)) / max(0.01, rt.get("t1", 3) - rt.get("t0", 0)))
            pts = [cam.lonlat(*p) for p in rt["points"]]
            path = _smooth_path(pts, rt.get("curve", 0.06), n=40)
            tip = IL.draw_dashed_route(
                frame,
                path,
                ease_in_out_cubic(k) if rt.get("ease", True) else k,
                t,
                self.u,
                color=tuple(rt.get("color", IL.ROUTE)),
                width=rt.get("width", 6),
            )
            if tip is not None:
                self._route_tips[i] = (tuple(tip), path)

    def _ink_labels(self, frame, cam, spec, t):
        from . import illustrated as IL

        for lb in spec.get("ink_labels", []):
            a = _ramp(t, lb.get("t_in", 0.3), lb.get("t_out"), 0.5)
            if a <= 0:
                continue
            k = ease_out_cubic(min(1, (t - lb.get("t_in", 0.3)) / 0.45))
            spr = IL.ink_label_sprite(
                lb["text"], int(lb.get("size", 40) * self.u), tuple(lb.get("color", IL.INK)), tuple(lb.get("halo", (244, 232, 206)))
            )
            x, y = cam.lonlat(*lb["lonlat"]) if "lonlat" in lb else (lb["xy"][0] * self.W, lb["xy"][1] * self.H)
            if lb.get("icon") == "swords":
                ic = IL.crossed_swords(int(lb.get("icon_size", 120) * self.u))
                O.paste(
                    frame,
                    ic,
                    x,
                    y,
                    a,
                    scale=(0.5 + 0.5 * ease_out_back(min(1, (t - lb.get("t_in", 0.3)) / 0.5))) * (1 + 0.06 * math.sin(t * 6)),
                )
                O.paste(frame, spr, x, y + lb.get("icon_size", 120) * 0.62 * self.u, a, anchor="mt", scale=0.85 + 0.15 * k)
                continue
            if lb.get("marker"):
                mk = IL.city_marker(int(14 * self.u))
                O.paste(frame, mk, x, y, a, scale=0.6 + 0.4 * k)
                pos = lb.get("pos", "above")
                if pos == "above":
                    O.paste(frame, spr, x, y - 18 * self.u, a, anchor="mb", scale=0.85 + 0.15 * k)
                elif pos == "below":
                    O.paste(frame, spr, x, y + 18 * self.u, a, anchor="mt", scale=0.85 + 0.15 * k)
                elif pos == "left":
                    O.paste(frame, spr, x - 20 * self.u, y, a, anchor="rm", scale=0.85 + 0.15 * k)
                else:
                    O.paste(frame, spr, x + 20 * self.u, y, a, anchor="lm", scale=0.85 + 0.15 * k)
            else:
                O.paste(frame, spr, x, y, a, scale=0.85 + 0.15 * k)

    def _characters(self, frame, cam, spec, t):
        from .characters import Character, place

        if not spec.get("characters"):
            return
        cache = getattr(self, "_char_cache", {})
        self._char_cache = cache
        for ch in spec["characters"]:
            a = _ramp(t, ch.get("t_in", 0), ch.get("t_out"), 0.35)
            if a <= 0:
                continue
            key = (ch["design"], int(ch.get("height", 170) * self.u))
            if key not in cache:
                cache[key] = Character(ch["design"], key[1])
            pose = {
                "t": t + ch.get("t_offset", 0),
                "action": ch.get("action", "idle"),
                "facing": ch.get("facing", 1),
                "point_deg": ch.get("point_deg", -35),
                "mouth": 0.0,
            }
            x = y = None
            if "follow_route" in ch and getattr(self, "_route_tips", {}).get(ch["follow_route"]):
                rt = spec["routes"][ch["follow_route"]]
                tip, path = self._route_tips[ch["follow_route"]]
                x, y = tip
                moving = rt.get("t0", 0) <= t <= rt.get("t1", 3)
                if moving:
                    # face along the route: compare with a point slightly behind the tip
                    d = np.hypot(*(path - np.array(tip)).T)
                    j = int(np.argmin(d))
                    prev = path[max(0, j - 3)]
                    if abs(tip[0] - prev[0]) > 0.5:
                        pose["facing"] = 1 if tip[0] >= prev[0] else -1
                    pose["action"] = "walk"
                    # crossing water? -> ride a small boat (land test against Natural Earth)
                    from ..geo import inv_merc, country_at

                    wx, wy = cam.to_world(x, y)
                    lon, lat = inv_merc(wx, wy)
                    if country_at(self.world, float(lon), float(lat)) is None:
                        pose["action"] = "idle"
                        O.paste(frame, _boat_sprite(int(120 * self.u)), x, y + 10 * self.u, a, anchor="mb")
                else:
                    pose.update(ch.get("arrive", {}))
            if x is None and "screen_keys" in ch:  # [[t, x_frac, y_frac, {pose}], ...] host-style placement
                kf = ch["screen_keys"]
                k0 = k1 = kf[0]
                u_ = 0.0
                for k0, k1 in zip(kf[:-1], kf[1:]):
                    if k0[0] <= t <= k1[0]:
                        u_ = ease_in_out_cubic((t - k0[0]) / max(0.01, k1[0] - k0[0]))
                        break
                else:
                    k0 = k1 = kf[-1] if t > kf[-1][0] else kf[0]
                x = lerp(k0[1], k1[1], u_) * self.W
                y = lerp(k0[2], k1[2], u_) * self.H
                if k0 is not k1 and abs(k1[1] - k0[1]) > 0.01 and 0 < u_ < 1:
                    pose["action"] = "walk"
                    pose["facing"] = 1 if k1[1] >= k0[1] else -1
                elif len(k0) > 3:
                    pose.update(k0[3] if u_ < 1 else (k1[3] if len(k1) > 3 else k0[3]))
            if x is None and "follow_route" in ch:  # route not started yet: wait at its first point
                x, y = cam.lonlat(*spec["routes"][ch["follow_route"]]["points"][0])
                pose.update(ch.get("start", {"action": "wave", "facing": 1}))
            if x is None:
                kf = ch["keys"]  # [[t, lon, lat, {pose overrides}], ...]
                if t <= kf[0][0]:
                    k0 = k1 = kf[0]
                    u_ = 0
                elif t >= kf[-1][0]:
                    k0 = k1 = kf[-1]
                    u_ = 0
                else:
                    for k0, k1 in zip(kf[:-1], kf[1:]):
                        if k0[0] <= t <= k1[0]:
                            break
                    u_ = (t - k0[0]) / max(0.01, k1[0] - k0[0])
                lon, lat = lerp(k0[1], k1[1], u_), lerp(k0[2], k1[2], u_)
                x, y = cam.lonlat(lon, lat)
                if k0 is not k1 and (k0[1], k0[2]) != (k1[1], k1[2]):
                    pose["action"] = "walk"
                    pose["facing"] = 1 if k1[1] >= k0[1] else -1
                elif len(k0) > 3:
                    pose.update(k0[3])
            if pose["action"] == "talk":
                pose["mouth"] = 0.5 + 0.5 * math.sin(t * 13)
            pop = ease_out_cubic(min(1, (t - ch.get("t_in", 0)) / 0.35))
            place(frame, cache[key], pose, x + ch.get("dx", 0) * self.u, y + ch.get("dy", 0) * self.u, a, scale=0.6 + 0.4 * pop)

    # ---------------------------------------------------------------- schematic army blocks for battle maps
    def _units(self, frame, cam, spec, t):
        for un in spec.get("units", []):
            a = _ramp(t, un.get("t_in", 0), un.get("t_out"), 0.5)
            if a <= 0:
                continue
            path = un["path"]  # [[t, lon, lat], ...]
            if t <= path[0][0]:
                lon, lat = path[0][1], path[0][2]
            elif t >= path[-1][0]:
                lon, lat = path[-1][1], path[-1][2]
            else:
                for (t0, a0, b0), (t1, a1, b1) in zip(path[:-1], path[1:]):
                    if t0 <= t <= t1:
                        kk = ease_in_out_cubic((t - t0) / max(0.01, t1 - t0))
                        lon, lat = lerp(a0, a1, kk), lerp(b0, b1, kk)
                        break
            x, y = cam.lonlat(lon, lat)
            img = O.unit_sprite(un["label"], tuple(un.get("color", S.ACCENT)), self.u, un.get("w", 1.0))
            O.paste(frame, img, x, y, a)

    # ---------------------------------------------------------------- illustrative environments
    def _landscape_frames(self, spec):
        from .landscape import Landscape

        L = Landscape(spec["landscape"], self.W, self.H, spec.get("seed", 3))
        N = spec["frames"]
        vig = O.vignette(self.W, self.H, 0.7)
        for i in range(N):
            t = i / self.fps
            f = L.render(t, spec["duration"], spec.get("pan", 1.0), spec.get("zoom", 0.05))
            f.alpha_composite(vig)
            yield f

    # ---------------------------------------------------------------- globe scenes
    def _globe_frames(self, spec):
        g = spec["globe"]
        N = spec["frames"]
        base_r = min(self.W, self.H) * 0.36
        for i in range(N):
            t = i / max(1, N - 1)
            if spec["type"] == "outro":
                k = ease_in_out_cubic(t)
                lon = g["lon"] + 40 * k
                lat = lerp(g["lat"], 12, k)
                R = base_r * lerp(2.4, 0.95, ease_out_cubic(min(1, t * 1.6)))
                hl = 1 - k
            else:
                k = ease_in_out_cubic(t)
                lon = lerp(g["lon"] - 75, g["lon"], ease_out_cubic(min(1, t * 1.15)))
                lat = lerp(10, g["lat"], k)
                zk = ease_in_out_cubic(max(0, (t - 0.45) / 0.55))
                R = base_r * math.exp(lerp(0, math.log(g.get("zoom", 3.2)), zk))
                hl = _clip01((t - 0.55) / 0.3)
            frame = self.globe.render(lon, lat, R, highlight=g.get("highlight"), hl_alpha=hl)
            if spec.get("vignette", True):
                frame.alpha_composite(O.vignette(self.W, self.H))
            if spec["type"] == "outro":
                frame.alpha_composite(Image.new("RGBA", frame.size, (2, 5, 12, int(150 * ease_in_out_cubic(min(1, t * 2))))))
            elif i < N:
                tt = i / self.fps
                a = _ramp(tt, 0.4, spec.get("title_out", 4.5), 0.6)
                if a > 0:
                    frame.alpha_composite(Image.new("RGBA", frame.size, (2, 5, 12, int(110 * a))))
            yield frame


def _boat_sprite(w):
    """Small illustrated boat (lateen sail) used when a character crosses the sea."""
    from .illustrated import INK

    ss = 3
    W_, H_ = w * ss, int(w * 0.9) * ss
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    hy = H_ * 0.72
    d.polygon(
        [(W_ * 0.02, hy), (W_ * 0.98, hy), (W_ * 0.8, H_ * 0.97), (W_ * 0.2, H_ * 0.97)],
        fill=(150, 98, 58, 255),
        outline=INK + (255,),
        width=2 * ss,
    )
    d.line([(W_ * 0.55, hy), (W_ * 0.55, H_ * 0.05)], fill=INK + (255,), width=2 * ss)
    d.polygon(
        [(W_ * 0.56, H_ * 0.06), (W_ * 0.95, hy - 6 * ss), (W_ * 0.57, hy - 6 * ss)],
        fill=(244, 236, 214, 255),
        outline=INK + (255,),
        width=2 * ss,
    )
    return img.reduce(ss)


def _smooth_path(pts, curve=0.18, n=80):
    """Quadratic-bezier smoothing between successive points; a gentle arc for 2-point routes."""
    pts = [np.asarray(p, float) for p in pts]
    out = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        mid = (a + b) / 2
        nrm = np.array([-(b - a)[1], (b - a)[0]])
        ctrl = mid + nrm * curve
        tt = np.linspace(0, 1, n)[:, None]
        seg = (1 - tt) ** 2 * a + 2 * (1 - tt) * tt * ctrl + tt**2 * b
        out.append(seg if i == 0 else seg[1:])
    return np.vstack(out)


def ease_out_back(t, s=1.70158):
    t = max(0.0, min(1.0, t)) - 1
    return t * t * ((s + 1) * t + s) + 1


def _clip01(x):
    return max(0.0, min(1.0, x))


def _ramp(t, t_in, t_out, dur):
    a = _clip01((t - t_in) / dur) if t_in is not None else 1.0
    if t_out is not None:
        a *= _clip01((t_out - t) / dur)
    return ease_in_out_cubic(a)
