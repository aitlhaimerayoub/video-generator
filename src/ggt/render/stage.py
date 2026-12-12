"""Cartoon "stage" scenes for character comedy (interiors, meme effects, camera punch-ins).

Backgrounds and props are procedural vector illustrations (original artwork). Meme editing tools:
punch-in zooms, camera shake, speed-line bursts, freeze-frame "dramatic pause", white flashes,
impact words and big outlined captions.
"""

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

from . import style as S
from ..util import ease_in_out_cubic, ease_out_cubic, lerp

INK = (52, 34, 26)
FLOOR = 0.66  # floor line (fraction of height); characters stand at ~0.65


def _aa(size, ss=2):
    img = Image.new("RGBA", (int(size[0] * ss), int(size[1] * ss)), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), ss


# ------------------------------------------------------------------ backgrounds (cached)
@lru_cache(maxsize=8)
def background(kind, W, H):
    img, d, ss = _aa((W, H), 2)
    w, h = W * ss, H * ss
    lw = 3 * ss
    if kind in ("dark_room",):
        d.rectangle((0, 0, w, h), fill=(52, 58, 96))
        for y in range(0, int(h * FLOOR), 90 * ss):  # wallpaper diamonds
            for x in range(0, w, 90 * ss):
                ox = 45 * ss if (y // (90 * ss)) % 2 else 0
                cx, cy = x + ox, y + 45 * ss
                d.polygon([(cx, cy - 16 * ss), (cx + 12 * ss, cy), (cx, cy + 16 * ss), (cx - 12 * ss, cy)], fill=(62, 70, 112))
        _window(d, w * 0.12, h * 0.12, w * 0.34, h * 0.24, ss, night=True)
        d.rectangle((w * 0.62, h * 0.16, w * 0.88, h * 0.30), fill=(120, 84, 52), outline=INK, width=lw)  # framed picture
        d.rectangle((w * 0.645, h * 0.175, w * 0.855, h * 0.285), fill=(90, 120, 110))
        d.polygon(
            [(w * 0.66, h * 0.28), (w * 0.73, h * 0.21), (w * 0.79, h * 0.26), (w * 0.84, h * 0.22), (w * 0.85, h * 0.28)],
            fill=(70, 96, 84),
        )
        _floor(d, w, h, ss, (120, 78, 48), (104, 66, 40))
    elif kind in ("lab", "lab_dark"):
        d.rectangle((0, 0, w, h), fill=(196, 140, 88))
        for x in range(0, w, 70 * ss):  # vertical planks
            d.line([(x, 0), (x, h * FLOOR)], fill=(176, 122, 74), width=2 * ss)
        for k, y in enumerate((0.16, 0.30)):  # shelves with jars and bottles
            d.rectangle((w * 0.04, h * y, w * 0.96, h * y + 14 * ss), fill=(122, 78, 44), outline=INK, width=lw)
            rng = np.random.default_rng(k + 3)
            x = w * 0.07
            while x < w * 0.93:
                col = [(72, 180, 190), (220, 90, 70), (240, 190, 70), (130, 200, 120), (170, 120, 210)][rng.integers(0, 5)]
                bw, bh = rng.uniform(40, 70) * ss, rng.uniform(60, 120) * ss
                top = h * y - bh
                if rng.random() < 0.5:
                    d.rounded_rectangle((x, top, x + bw, h * y), 10 * ss, fill=col + (230,), outline=INK, width=lw)
                    d.rectangle((x + bw * 0.2, top - 14 * ss, x + bw * 0.8, top + 4 * ss), fill=(150, 110, 70), outline=INK, width=lw)
                else:
                    d.ellipse((x, top + bh * 0.3, x + bw, h * y + 4 * ss), fill=col + (230,), outline=INK, width=lw)
                    d.rectangle((x + bw * 0.38, top, x + bw * 0.62, top + bh * 0.4), fill=col + (230,), outline=INK, width=lw)
                d.line([(x + bw * 0.25, top + bh * 0.45), (x + bw * 0.25, h * y - 10 * ss)], fill=(255, 255, 255, 120), width=4 * ss)
                x += bw + rng.uniform(16, 40) * ss
        # wall clock
        cx, cy, r = w * 0.12, h * 0.375, 70 * ss
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(250, 242, 220), outline=INK, width=lw * 2)
        for i in range(12):
            a = i * math.pi / 6
            d.line(
                [(cx + math.cos(a) * r * 0.8, cy + math.sin(a) * r * 0.8), (cx + math.cos(a) * r * 0.92, cy + math.sin(a) * r * 0.92)],
                fill=INK,
                width=lw,
            )
        # work bench with wires and battery jars
        B = 0.50  # bench top
        d.rectangle((0, h * B, w, h * (B + 0.03)), fill=(110, 70, 40), outline=INK, width=lw)
        d.rectangle((w * 0.06, h * (B + 0.03), w * 0.10, h * FLOOR), fill=(96, 60, 34), outline=INK, width=lw)
        d.rectangle((w * 0.90, h * (B + 0.03), w * 0.94, h * FLOOR), fill=(96, 60, 34), outline=INK, width=lw)
        for i in range(3):
            x0 = w * (0.04 + i * 0.07)
            d.rounded_rectangle((x0, h * (B - 0.06), x0 + 60 * ss, h * B), 8 * ss, fill=(140, 200, 210, 220), outline=INK, width=lw)
            d.rectangle((x0 + 14 * ss, h * (B - 0.065), x0 + 46 * ss, h * (B - 0.055)), fill=(90, 90, 90), outline=INK, width=2 * ss)
        d.line(
            [(w * 0.08, h * (B - 0.065)), (w * 0.3, h * (B - 0.1)), (w * 0.45, h * (B - 0.04)), (w * 0.72, h * (B - 0.08))],
            fill=(200, 80, 50),
            width=4 * ss,
            joint="curve",
        )
        d.ellipse((w * 0.74, h * (B - 0.13), w * 0.90, h * B), fill=(210, 236, 240, 170), outline=INK, width=lw)  # glass bell jar
        d.rectangle((w * 0.73, h * (B - 0.005), w * 0.91, h * (B + 0.005)), fill=(90, 90, 96), outline=INK, width=lw)
        _floor(d, w, h, ss, (150, 100, 60), (132, 86, 50))
    elif kind == "bedroom":
        d.rectangle((0, 0, w, h), fill=(66, 56, 116))
        _window(d, w * 0.55, h * 0.10, w * 0.90, h * 0.30, ss, night=True, city=True)
        d.rounded_rectangle((w * 0.08, h * 0.12, w * 0.36, h * 0.28), 12 * ss, fill=(240, 120, 150), outline=INK, width=lw)  # poster
        d.ellipse((w * 0.15, h * 0.15, w * 0.29, h * 0.25), fill=(255, 220, 120), outline=INK, width=lw)
        # bed
        d.rounded_rectangle((w * 0.02, h * 0.50, w * 0.60, h * 0.64), 30 * ss, fill=(90, 140, 200), outline=INK, width=lw)
        d.rounded_rectangle((w * 0.04, h * 0.46, w * 0.24, h * 0.53), 30 * ss, fill=(240, 240, 250), outline=INK, width=lw)
        # desk with lamp
        d.rectangle((w * 0.62, h * 0.53, w * 0.98, h * 0.56), fill=(160, 110, 70), outline=INK, width=lw)
        d.rectangle((w * 0.66, h * 0.56, w * 0.69, h * FLOOR), fill=(140, 94, 60), outline=INK, width=lw)
        d.rectangle((w * 0.92, h * 0.56, w * 0.95, h * FLOOR), fill=(140, 94, 60), outline=INK, width=lw)
        d.line([(w * 0.92, h * 0.53), (w * 0.90, h * 0.44), (w * 0.84, h * 0.40)], fill=(60, 60, 70), width=6 * ss)
        d.polygon([(w * 0.78, h * 0.41), (w * 0.88, h * 0.36), (w * 0.90, h * 0.42)], fill=(250, 200, 80), outline=INK)
        _floor(d, w, h, ss, (120, 96, 150), (104, 82, 134))
    elif kind.startswith("burst"):
        cols = {
            "burst": ((255, 206, 84), (255, 170, 60)),
            "burst_blue": ((96, 190, 240), (70, 150, 220)),
            "burst_pink": ((255, 150, 180), (240, 110, 150)),
        }[kind]
        d.rectangle((0, 0, w, h), fill=cols[0])
        cx, cy = w / 2, h * 0.45
        R = max(w, h) * 1.2
        for i in range(24):
            if i % 2:
                a0, a1 = i * 2 * math.pi / 24, (i + 1) * 2 * math.pi / 24
                d.polygon(
                    [(cx, cy), (cx + math.cos(a0) * R, cy + math.sin(a0) * R), (cx + math.cos(a1) * R, cy + math.sin(a1) * R)], fill=cols[1]
                )
        # halftone dots for comic feel
        for y in range(0, h, 26 * ss):
            for x in range(0, w, 26 * ss):
                r_ = 4 * ss * (math.hypot(x - cx, y - cy) / R)
                if r_ > 0.6 * ss:
                    d.ellipse((x - r_, y - r_, x + r_, y + r_), fill=(255, 255, 255, 60))
    return img.reduce(ss).convert("RGB")


def _floor(d, w, h, ss, c1, c2):
    d.rectangle((0, h * FLOOR, w, h), fill=c1)
    for i, y in enumerate(np.linspace(h * FLOOR, h, 7)):
        d.line([(0, y), (w, y)], fill=c2, width=3 * ss)
        for x in np.arange((i % 2) * 120 * ss, w, 240 * ss):
            d.line([(x, y), (x, y + (h * (1 - FLOOR)) / 6)], fill=c2, width=3 * ss)
    d.line([(0, h * FLOOR), (w, h * FLOOR)], fill=INK, width=4 * ss)


def _window(d, x0, y0, x1, y1, ss, night=True, city=False):
    d.rectangle((x0, y0, x1, y1), fill=(24, 32, 70) if night else (150, 210, 250), outline=INK, width=6 * ss)
    if night:
        mx, my, mr = x0 + (x1 - x0) * 0.7, y0 + (y1 - y0) * 0.3, (x1 - x0) * 0.12
        d.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(250, 244, 210))
        rng = np.random.default_rng(2)
        for _ in range(14):
            sx, sy = rng.uniform(x0 + 10, x1 - 10), rng.uniform(y0 + 10, y1 - 10)
            d.ellipse((sx - 3 * ss, sy - 3 * ss, sx + 3 * ss, sy + 3 * ss), fill=(255, 255, 230))
    if city:
        rng = np.random.default_rng(5)
        x = x0
        while x < x1:
            bw = rng.uniform(30, 70) * ss
            bh = rng.uniform(0.25, 0.7) * (y1 - y0)
            d.rectangle((x, y1 - bh, min(x1, x + bw), y1), fill=(30, 26, 60))
            for wy in np.arange(y1 - bh + 10 * ss, y1 - 10 * ss, 22 * ss):
                for wx in np.arange(x + 8 * ss, min(x1, x + bw) - 8 * ss, 18 * ss):
                    if rng.random() < 0.5:
                        d.rectangle((wx, wy, wx + 7 * ss, wy + 9 * ss), fill=(255, 220, 120))
            x += bw + 4 * ss
    d.line([((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1)], fill=INK, width=5 * ss)
    d.line([(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)], fill=INK, width=5 * ss)


# ------------------------------------------------------------------ dynamic props
def draw_clock_hands(frame, W, H, t, speed=6.0, xy=(0.12, 0.375), r=70):
    img, d, ss = _aa((260, 260))
    c = 130 * ss
    a1 = t * speed - math.pi / 2
    a2 = t * speed / 12 - math.pi / 2
    d.line([(c, c), (c + math.cos(a1) * r * 0.75 * ss, c + math.sin(a1) * r * 0.75 * ss)], fill=INK, width=5 * ss)
    d.line([(c, c), (c + math.cos(a2) * r * 0.5 * ss, c + math.sin(a2) * r * 0.5 * ss)], fill=INK, width=8 * ss)
    d.ellipse((c - 8 * ss, c - 8 * ss, c + 8 * ss, c + 8 * ss), fill=(200, 60, 50))
    sm = img.reduce(ss)
    frame.alpha_composite(sm, (int(W * xy[0] - 130), int(H * xy[1] - 130)))


def draw_hanging_bulb(frame, W, H, t, state, xy=(0.5, 0.30), scale=1.0, on_k=1.0):
    """Big hanging lamp: state off / flicker / on (on_k 0..1 brightness)."""
    cx, cy = W * xy[0], H * xy[1]
    s = scale
    if state == "flicker":
        on_k = 0.5 + 0.5 * (math.sin(t * 47) > 0.2)
    elif state == "off":
        on_k = 0.0
    if on_k > 0:
        glow = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for rr, al in ((520, 26), (360, 40), (230, 60), (140, 90)):
            R = rr * s * (0.85 + 0.15 * on_k)
            gd.ellipse((cx - R, cy - R, cx + R, cy + R), fill=(255, 226, 120, int(al * on_k)))
        frame.alpha_composite(glow.filter(ImageFilter.GaussianBlur(30)))
        rays = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        rd = ImageDraw.Draw(rays)
        for i in range(16):
            a = i * math.pi / 8 + t * 0.6
            L0, L1 = 130 * s, (300 + 40 * math.sin(t * 5 + i)) * s
            rd.line(
                [(cx + math.cos(a) * L0, cy + math.sin(a) * L0), (cx + math.cos(a) * L1, cy + math.sin(a) * L1)],
                fill=(255, 240, 170, int(150 * on_k)),
                width=int(10 * s),
            )
        frame.alpha_composite(rays.filter(ImageFilter.GaussianBlur(2)))
    img, d, ss = _aa((420 * s, 520 * s))
    k = ss * s
    bx, by = 210 * k, 250 * k
    d.line([(bx, 0), (bx, by - 160 * k)], fill=INK, width=int(6 * k))
    d.rectangle((bx - 40 * k, by - 175 * k, bx + 40 * k, by - 105 * k), fill=(160, 160, 166), outline=INK, width=int(5 * k))
    for yy in range(3):
        d.line([(bx - 40 * k, by - 160 * k + yy * 18 * k), (bx + 40 * k, by - 152 * k + yy * 18 * k)], fill=INK, width=int(3 * k))
    glass = (255, 248, 200, 255) if on_k > 0.3 else (226, 238, 244, 235)
    d.ellipse((bx - 105 * k, by - 120 * k, bx + 105 * k, by + 95 * k), fill=glass, outline=INK, width=int(6 * k))
    fil = (255, 150, 40) if on_k > 0.3 else (110, 90, 80)
    d.line(
        [
            (bx - 20 * k, by - 105 * k),
            (bx - 20 * k, by - 20 * k),
            (bx - 10 * k, by - 35 * k),
            (bx, by - 15 * k),
            (bx + 10 * k, by - 35 * k),
            (bx + 20 * k, by - 20 * k),
            (bx + 20 * k, by - 105 * k),
        ],
        fill=fil,
        width=int(5 * k),
        joint="curve",
    )
    d.arc((bx - 70 * k, by - 90 * k, bx - 20 * k, by - 20 * k), 190, 260, fill=(255, 255, 255, 200), width=int(8 * k))
    sm = img.reduce(ss)
    frame.alpha_composite(sm, (int(cx - sm.width / 2), int(cy - 250 * s)))


def draw_poof(frame, W, H, t, t0, xy, size=1.0):
    """Cartoon explosion puff with sparks, 0.9 s."""
    k = (t - t0) / 0.9
    if not 0 <= k <= 1:
        return
    cx, cy = W * xy[0], H * xy[1]
    img, d, ss = _aa((600 * size, 600 * size))
    c = 300 * size * ss
    grow = ease_out_cubic(min(1, k * 2.2))
    fade = 1 - max(0, (k - 0.55) / 0.45)
    rng = np.random.default_rng(7)
    for i in range(9):
        a = i * 2 * math.pi / 9 + 0.3
        r = (90 + 40 * rng.random()) * size * ss * grow
        R = (70 + 30 * rng.random()) * size * ss * grow
        x, y = c + math.cos(a) * r, c + math.sin(a) * r * 0.8
        d.ellipse((x - R, y - R, x + R, y + R), fill=(120, 116, 112, int(230 * fade)), outline=INK + (int(255 * fade),), width=4 * ss)
    R = 110 * size * ss * grow
    d.ellipse((c - R, c - R, c + R, c + R), fill=(250, 210, 90, int(240 * fade)), outline=INK + (int(255 * fade),), width=4 * ss)
    for i in range(10):
        a = i * 2 * math.pi / 10
        L0, L1 = 140 * size * ss * grow, 240 * size * ss * grow
        d.line(
            [(c + math.cos(a) * L0, c + math.sin(a) * L0), (c + math.cos(a) * L1, c + math.sin(a) * L1)],
            fill=(255, 140, 40, int(255 * fade)),
            width=8 * ss,
        )
    sm = img.reduce(ss)
    frame.alpha_composite(sm, (int(cx - sm.width / 2), int(cy - sm.height / 2)))


def speedlines(frame, W, H, t, center=(0.5, 0.45), alpha=1.0):
    img = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = W * center[0], H * center[1]
    rng = np.random.default_rng(int(t * 30) % 7)
    for i in range(70):
        a = rng.uniform(0, 2 * math.pi)
        r0 = rng.uniform(0.32, 0.5) * max(W, H)
        r1 = r0 + rng.uniform(0.3, 0.7) * max(W, H)
        w_ = rng.uniform(3, 12)
        d.line(
            [(cx + math.cos(a) * r0, cy + math.sin(a) * r0), (cx + math.cos(a) * r1, cy + math.sin(a) * r1)],
            fill=(255, 255, 255, int(200 * alpha)),
            width=int(w_),
        )
    frame.alpha_composite(img)


def lighting(frame, lights, dark, t):
    """Darken the scene except around light sources. lights: [(x, y, radius, intensity)] in pixels."""
    W, H = frame.size
    sc = 4
    from PIL import ImageChops

    mask = Image.new("L", (W // sc, H // sc), int(255 * dark))
    for x, y, r, inten in lights:  # each light is its own mask; overlapping lights combine (darkest wins)
        lm = Image.new("L", mask.size, int(255 * dark))
        md = ImageDraw.Draw(lm)
        for k in range(6, 0, -1):
            rr = r * k / 6 / sc
            v = int(255 * dark * (1 - inten * (1 - (k - 1) / 6) ** 0.8))
            md.ellipse((x / sc - rr, y / sc - rr, x / sc + rr, y / sc + rr), fill=v)
        mask = ImageChops.darker(mask, lm)
    mask = mask.filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.Resampling.BILINEAR)
    shade = Image.new("RGBA", (W, H), (10, 8, 30, 255))
    shade.putalpha(mask)
    frame.alpha_composite(shade)
    warm = Image.new("RGBA", (W // sc, H // sc), (0, 0, 0, 0))
    wd = ImageDraw.Draw(warm)
    for x, y, r, inten in lights:
        rr = r * 0.6 / sc
        wd.ellipse((x / sc - rr, y / sc - rr, x / sc + rr, y / sc + rr), fill=(255, 170, 60, int(80 * inten)))
        r2 = r * 0.16 / sc  # hot core around the flame / filament
        wd.ellipse((x / sc - r2, y / sc - r2, x / sc + r2, y / sc + r2), fill=(255, 226, 150, int(150 * inten)))
    frame.alpha_composite(warm.filter(ImageFilter.GaussianBlur(14)).resize((W, H), Image.Resampling.BILINEAR))


def camera(frame, zoom, cx, cy, shake=0.0, t=0.0):
    """Punch-in / shake on the composed stage. cx, cy = focus point in 0..1."""
    W, H = frame.size
    if zoom <= 1.001 and shake <= 0:
        return frame
    zoom = max(1.0 + 0.03 * shake, zoom)  # shaking needs a small margin so the frame never shows its edge
    cw, ch = W / zoom, H / zoom
    x0 = min(max(0, cx * W - cw / 2), W - cw)
    y0 = min(max(0, cy * H - ch / 2), H - ch)
    if shake > 0:
        x0 += math.sin(t * 71) * shake * W * 0.01
        y0 += math.cos(t * 53) * shake * H * 0.01
        x0 = min(max(0, x0), W - cw)
        y0 = min(max(0, y0), H - ch)
    return frame.resize((W, H), Image.Resampling.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))


def freeze_look(frame, k):
    """Dramatic pause: desaturate + darken edges (k 0..1)."""
    if k <= 0:
        return frame
    g = ImageEnhance.Color(frame.convert("RGB")).enhance(1 - 0.85 * k)
    g = ImageEnhance.Brightness(g).enhance(1 - 0.18 * k)
    return g.convert("RGBA")


@lru_cache(maxsize=64)
def meme_caption(text, W, size=78, color=(255, 255, 255), stroke=(16, 12, 10)):
    """Big outlined caption (meme style), wrapped, Arabic-aware."""
    from . import overlays as O

    fnt = S.font(S.FONT_AR_TITLE if S.has_arabic(text) else S.FONT_TITLE, size)
    lines = O.wrap(text, fnt, W * 0.88)
    kw = S.text_kwargs(text)
    lh = int(size * 1.35)
    sw = max(4, int(size * 0.11))
    tw = int(max(fnt.getlength(l, **kw) for l in lines)) + 4 * sw
    img = Image.new("RGBA", (tw, lh * len(lines) + 4 * sw), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        lw_ = fnt.getlength(l, **kw)
        d.text(
            ((tw - lw_) / 2, 2 * sw + i * lh - size * 0.22),
            l,
            font=fnt,
            fill=color + (255,),
            stroke_width=sw,
            stroke_fill=stroke + (255,),
            **kw,
        )
    sh = img.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.5))
    out = Image.new("RGBA", (img.width + 10, img.height + 12), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", sh.size, (0, 0, 0, 255)), (6, 10), sh)
    out.alpha_composite(img)
    return out


@lru_cache(maxsize=16)
def name_tag(name, sub, W):
    fnt = S.font(S.FONT_AR_TITLE, 70)
    fs = S.font(S.FONT_AR_BODY, 38)
    kw = S.text_kwargs(name)
    w = int(max(fnt.getlength(name, **kw), fs.getlength(sub, **S.text_kwargs(sub))) + 90)
    h = 170
    img, d, ss = _aa((w + 20, h + 20))
    d.rounded_rectangle((10 * ss, 10 * ss, (w + 10) * ss, (h + 10) * ss), 24 * ss, fill=(255, 255, 255, 255), outline=INK, width=6 * ss)
    d.rounded_rectangle((10 * ss, 10 * ss, (w + 10) * ss, 70 * ss), 24 * ss, fill=(255, 200, 60, 255))
    d.rectangle((10 * ss, 46 * ss, (w + 10) * ss, 70 * ss), fill=(255, 200, 60, 255))
    d.rounded_rectangle((10 * ss, 10 * ss, (w + 10) * ss, (h + 10) * ss), 24 * ss, outline=INK, width=6 * ss)
    img = img.reduce(ss)
    d = ImageDraw.Draw(img)
    nw = fnt.getlength(name, **kw)
    d.text(((w + 20 - nw) / 2, 6), name, font=fnt, fill=INK + (255,), **kw)
    sw = fs.getlength(sub, **S.text_kwargs(sub))
    d.text(((w + 20 - sw) / 2, 104), sub, font=fs, fill=(90, 70, 60, 255), **S.text_kwargs(sub))
    return img


# ------------------------------------------------------------------ scene driver
def _interp_keys(keys, t, default):
    """keys [[t, v], ...] piecewise linear (eased)."""
    if not keys:
        return default
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys[:-1], keys[1:]):
        if t0 <= t <= t1:
            return lerp(v0, v1, ease_in_out_cubic((t - t0) / max(1e-6, t1 - t0)))
    return keys[-1][1]


def _cam_at(keys, t):
    """keys [[t, zoom, cx, cy, dur]]: at time t move from the previous value to this one over dur (snappy ease-out)."""
    z, cx, cy = 1.0, 0.5, 0.5
    for k in keys:
        if t < k[0]:
            break
        dur = k[4] if len(k) > 4 else 0.25
        a = 1.0 if dur <= 0 else ease_out_cubic(min(1.0, (t - k[0]) / dur))
        z, cx, cy = lerp(z, k[1], a), lerp(cx, k[2], a), lerp(cy, k[3], a)
    return z, cx, cy


def _char_state(ch, t):
    x, y = ch["x"], ch["y"]
    pose = dict(ch.get("pose", {}))
    keys = ch.get("keys", [])
    prev = None
    for k in keys:  # [t, x, y, {pose}, move_dur]
        if t < k[0]:
            break
        prev = k
    if prev is not None:
        i = keys.index(prev)
        px, py = (keys[i - 1][1], keys[i - 1][2]) if i > 0 else (x, y)
        dur = prev[4] if len(prev) > 4 else 0.0
        a = 1.0 if dur <= 0 else ease_in_out_cubic(min(1.0, (t - prev[0]) / dur))
        x, y = lerp(px, prev[1], a), lerp(py, prev[2], a)
        if len(prev) > 3 and prev[3]:
            pose.update(prev[3])
        if dur > 0 and a < 1 and (px, py) != (prev[1], prev[2]):
            pose.setdefault("action", "walk")
            if pose.get("action") == "idle":
                pose["action"] = "walk"
    return x, y, pose


def stage_frames(spec, W, H, fps, times=None):
    from .characters import Character, place

    st = spec["stage"]
    N = spec["frames"]
    bg = background(st["bg"], W, H).convert("RGBA")
    from . import overlays as O

    vig = O.vignette(W, H, st.get("vignette", 0.45)) if st.get("vignette", 0.45) else None
    chars = []
    for ch in st.get("chars", []):
        chars.append((ch, Character(ch["design"], ch.get("h", 520))))
    for t in times if times is not None else [i / fps for i in range(N)]:
        f = bg.copy()
        if st.get("clock"):
            c = st["clock"]
            draw_clock_hands(f, W, H, t, c.get("speed", 6.0), (c["x"], c["y"]))
        if st.get("burst_spin"):
            pass
        for b in st.get("bulbs", []):
            if not (b.get("t_in", 0) <= t < b.get("t_out", 1e9)):
                continue
            state = "off"
            for k in b.get("states", []):
                if t >= k[0]:
                    state = k[1]
            on_k = 1.0
            if state == "on" and b.get("on_ramp"):
                t_on = [k[0] for k in b["states"] if k[1] == "on"][-1]
                on_k = ease_out_cubic(min(1, (t - t_on) / b["on_ramp"]))
            pop_in = ease_out_cubic(min(1, (t - b.get("t_in", 0)) / 0.2)) if b.get("t_in", 0) > 0 else 1.0
            draw_hanging_bulb(f, W, H, t, state, (b["x"], b["y"]), b.get("scale", 1.0) * (0.5 + 0.5 * pop_in), on_k)
        positions = []
        for ch, C in chars:
            if not (ch.get("t_in", 0) <= t < ch.get("t_out", 1e9)):
                positions.append(None)
                continue
            x, y, pose = _char_state(ch, t)
            pose["t"] = t
            if pose.get("action") == "talk":
                pose["mouth"] = 0.5 + 0.5 * math.sin(t * 13)
            if pose.get("shiver"):
                x += math.sin(t * 60) * 0.004
            sc = 1.0
            if ch.get("t_in", 0) > 0:
                sc = 0.4 + 0.6 * ease_out_back(min(1, (t - ch["t_in"]) / 0.3))
            bump = pose.pop("bump", None)  # quick squash on a beat
            if bump is not None and 0 <= t - bump < 0.25:
                sc *= 1 + 0.12 * math.sin(math.pi * (t - bump) / 0.25)
            place(f, C, pose, x * W, y * H, 1.0, sc)
            positions.append((x * W, y * H, C.height_px, pose))
        for p in st.get("poofs", []):
            draw_poof(f, W, H, t, p["t"], (p["x"], p["y"]), p.get("size", 1.0))
        dark = _interp_keys(st.get("dark", []), t, 0.0)
        if dark > 0.01:
            lights = []
            for L in st.get("lights", []):
                if not (L.get("t_in", 0) <= t < L.get("t_out", 1e9)):
                    continue
                inten = L.get("i", 1.0)
                if L.get("flicker"):
                    inten *= 0.86 + 0.08 * math.sin(t * 17 + L.get("seed", 0)) + 0.06 * math.sin(t * 31 + 2 * L.get("seed", 0))
                if "char" in L:
                    pos = positions[L["char"]]
                    if pos is None:
                        continue
                    lx, ly = pos[0] + L.get("dx", 0) * pos[2], pos[1] + L.get("dy", 0) * pos[2]
                else:
                    lx, ly = L["x"] * W, L["y"] * H
                lights.append((lx, ly, L.get("r", 420), inten))
            lighting(f, lights, dark, t)
        for a0, a1, cx, cy in st.get("speedlines", []):
            if a0 <= t < a1:
                speedlines(f, W, H, t, (cx, cy), min(1, (t - a0) / 0.1, (a1 - t) / 0.1))
        z, cx, cy = _cam_at(st.get("cam", []), t)
        shake = 0.0
        for a0, a1, amp in st.get("shake", []):
            if a0 <= t < a1:
                shake = max(shake, amp * (1 - (t - a0) / (a1 - a0)))
        intro = st.get("intro")
        if intro == "zoom" and t < 0.25:
            z *= 1 + 0.35 * (1 - ease_out_cubic(t / 0.25))
        if z > 1.001 or shake > 0:
            f = camera(f, max(1.0, z), cx, cy, shake, t)
        fk = 0.0
        for a0, a1 in st.get("freeze", []):
            if a0 <= t < a1:
                fk = min(1, (t - a0) / 0.12, (a1 - t) / 0.12)
        f = freeze_look(f, fk)
        for c in st.get("captions", []):
            if not (c["t_in"] <= t < c.get("t_out", 1e9)):
                continue
            img = meme_caption(
                c["text"], W, c.get("size", 84), tuple(c.get("color", (255, 255, 255))), tuple(c.get("stroke", (16, 12, 10)))
            )
            k = (t - c["t_in"]) / 0.22
            s = ease_out_back(min(1, k)) if c.get("pop", True) else 1.0
            out_k = min(1, (c.get("t_out", 1e9) - t) / 0.12)
            if s <= 0.02 or out_k <= 0:
                continue
            rot = c.get("rot", 0) + (math.sin(t * 9) * c.get("wiggle", 0))
            im = img
            if abs(s - 1) > 0.01:
                im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.Resampling.BILINEAR)
            if rot:
                im = im.rotate(rot, Image.Resampling.BICUBIC, expand=True)
            if out_k < 1:
                im = im.copy()
                im.putalpha(im.getchannel("A").point(lambda v: int(v * out_k)))  # noqa: B023 - evaluated immediately
            x = c.get("x", 0.5) * W - im.width / 2
            y = c["y"] * H - im.height / 2
            f.alpha_composite(im, (int(x), int(y)))
        if st.get("counter"):
            c = st["counter"]
            if c["t0"] <= t:
                k = min(1, (t - c["t0"]) / (c["t1"] - c["t0"]))
                val = int(c["from"] + (c["to"] - c["from"]) * (k**1.6))
                txt = c.get("fmt", "{v}").format(v=f"{val:,}" if c.get("comma", True) else val)
                img = meme_caption(txt, W, c.get("size", 96), tuple(c.get("color", (255, 214, 64))))
                f.alpha_composite(img, (int(c["x"] * W - img.width / 2), int(c["y"] * H - img.height / 2)))
        nt = st.get("name_tag")
        if nt and nt["t_in"] <= t < nt.get("t_out", 1e9):
            img = name_tag(nt["name"], nt["sub"], W)
            k = ease_out_back(min(1, (t - nt["t_in"]) / 0.3))
            x = lerp(-img.width, W / 2 - img.width / 2, k)
            f.alpha_composite(img, (int(x), int(nt["y"] * H)))
        for ft in st.get("flash", []):
            if 0 <= t - ft < 0.18:
                a = 1 - (t - ft) / 0.18
                f.alpha_composite(Image.new("RGBA", f.size, (255, 255, 255, int(235 * a))))
        if vig is not None:
            f.alpha_composite(vig)
        yield f


def ease_out_back(t, s=1.70158):
    t = max(0.0, min(1.0, t)) - 1
    return t * t * ((s + 1) * t + s) + 1
