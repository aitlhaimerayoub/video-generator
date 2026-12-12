"""'Noir' shots: dark, cinematic, near-realistic night scenes for mystery / suspense Shorts.

Everything is procedural (original artwork): soft-lit interiors painted with gradients and blur, a backlit
human silhouette (no cartoon outlines), a smartphone UI in close-up, rain on glass, lightning, film grain,
vignette and a cold colour grade. Driven by a scene spec of type "noir":

    {"type": "noir", "shot": "bedroom" | "man_bed" | "phone" | "hallway" | "door" | "black",
     "noir": {... shot parameters and timed events ...}}
"""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageChops

from . import style as S
from ..util import ease_in_out_cubic, ease_out_cubic, lerp

PHONE_BLUE = (150, 190, 255)


def _blur(img, r):
    return img.filter(ImageFilter.GaussianBlur(r))


def _keys(keys, t, default=0.0):
    if not keys:
        return default
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys[:-1], keys[1:]):
        if t0 <= t <= t1:
            return lerp(v0, v1, ease_in_out_cubic((t - t0) / max(1e-6, t1 - t0)))
    return keys[-1][1]


@lru_cache(maxsize=32)
def _vgrad(W, H, top, bottom):
    a = np.linspace(0, 1, H)[:, None, None]
    arr = np.array(top, float) * (1 - a) + np.array(bottom, float) * a
    return Image.fromarray(np.repeat(arr, W, axis=1).astype(np.uint8), "RGB")


def _glow(size, color, alpha=255, blur=None):
    return _glow_c(tuple(int(v) for v in size), tuple(color), int(round(alpha / 6) * 6), blur)


@lru_cache(maxsize=256)
def _glow_c(size, color, alpha, blur):
    w, h = size
    img = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((w / 2, h / 2, w * 1.5, h * 1.5), fill=color + (alpha,))
    return _blur(img, blur or max(w, h) / 3)


@lru_cache(maxsize=8)
def grain_rgba(W, H, strength, n=6, seed=3):
    """Pre-made film-grain layers (RGBA) composited in one fast step per frame."""
    rng = np.random.default_rng(seed)
    out = []
    a = int(255 * min(1.0, strength * 0.55))
    for _ in range(n):
        g = rng.normal(128, 40, (H // 2, W // 2)).clip(0, 255).astype(np.uint8)
        L = Image.fromarray(g, "L").resize((W, H), Image.Resampling.BILINEAR)
        img = Image.merge("RGBA", (L, L, L, Image.new("L", (W, H), a)))
        out.append(img)
    return out


@lru_cache(maxsize=4)
def grain_bank(W, H, n=6, seed=3):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        g = rng.normal(128, 26, (H // 2, W // 2)).clip(0, 255).astype(np.uint8)
        out.append(Image.fromarray(g, "L").resize((W, H), Image.Resampling.BILINEAR))
    return out


@lru_cache(maxsize=4)
def vignette(W, H, strength=0.75):
    y, x = np.mgrid[0:H, 0:W]
    d = np.sqrt(((x - W / 2) / (W / 2)) ** 2 * 0.8 + ((y - H / 2) / (H / 2)) ** 2)
    a = np.clip((d - 0.45) / 0.75, 0, 1) ** 1.6 * 255 * strength
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
    return img


# ------------------------------------------------------------------ rain
@lru_cache(maxsize=8)
def rain_layer(w, h, seed=0, density=1.0):
    """Tileable layer of slanted rain streaks (drawn twice the height so it can scroll)."""
    rng = np.random.default_rng(seed)
    img = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for _ in range(int(w * h / 1400 * density)):
        x, y = rng.uniform(-40, w), rng.uniform(0, h * 2)
        L = rng.uniform(25, 70)
        a = int(rng.uniform(40, 120))
        d.line([(x, y), (x + L * 0.18, y + L)], fill=(200, 215, 240, a), width=int(rng.choice([1, 1, 2])))
    return img


def draw_rain(frame, box, t, speed=1400, seed=0, alpha=1.0, density=1.0):
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    lay = rain_layer(w, h, seed, density)
    off = int((t * speed) % h)
    crop = lay.crop((0, h - off, w, 2 * h - off))
    if alpha < 1:
        crop = crop.copy()
        crop.putalpha(crop.getchannel("A").point(lambda v: int(v * alpha)))
    frame.alpha_composite(crop, (x0, y0))


@lru_cache(maxsize=8)
def glass_drops(w, h, seed=0):
    """Static droplets + a few trickles on a window pane."""
    rng = np.random.default_rng(seed + 9)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for _ in range(int(w * h / 2500)):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        r = rng.uniform(1.5, 5)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(210, 225, 255, int(rng.uniform(50, 120))))
        d.ellipse((x - r * 0.4, y - r * 0.7, x + r * 0.1, y - r * 0.2), fill=(255, 255, 255, 120))
    for _ in range(int(w / 40)):
        x = rng.uniform(0, w)
        y = rng.uniform(0, h * 0.6)
        pts = []
        for k in range(30):
            pts.append((x + math.sin(k * 0.7 + x) * 3, y))
            y += rng.uniform(8, 20)
        d.line(pts, fill=(200, 220, 255, 70), width=3)
    return img


# ------------------------------------------------------------------ human silhouette (no face details)
def silhouette(h, pose="stand", rim=(120, 150, 210), rim_side=1, phone=True, phone_on=1.0, t=0.0, breath=True):
    """Backlit figure. pose: stand | sit | recoil. Returns (sprite RGBA, phone_xy relative to sprite)."""
    s = h / 1000.0
    W_, H_ = int(620 * s), int(1060 * s)
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = W_ / 2
    br = 1 + (0.008 * math.sin(t * 2 * math.pi / 3.6) if breath else 0)
    head_c = (cx + (10 * s if pose == "recoil" else 0), 150 * s)
    hr = 78 * s
    body = []
    if pose == "sit":
        body = [(cx - 150 * s, 330 * s), (cx + 150 * s, 330 * s), (cx + 175 * s, 640 * s), (cx + 230 * s, 650 * s),
                (cx + 260 * s, 760 * s), (cx - 260 * s, 760 * s), (cx - 175 * s, 640 * s)]
    else:
        body = [(cx - 150 * s, 330 * s), (cx + 150 * s, 330 * s), (cx + 130 * s, 640 * s), (cx + 95 * s, 1040 * s),
                (cx + 20 * s, 1040 * s), (cx, 700 * s), (cx - 20 * s, 1040 * s), (cx - 95 * s, 1040 * s), (cx - 130 * s, 640 * s)]
    body = [(x, 330 * s + (y - 330 * s) * br) for x, y in body]
    neck = (cx - 38 * s, head_c[1] + hr * 0.6, cx + 38 * s, 345 * s)
    sh = (cx - 190 * s, 290 * s, cx + 190 * s, 420 * s)
    # phone hand position
    px, py = (cx + 70 * s, 300 * s) if pose != "recoil" else (cx + 150 * s, 420 * s)
    arm = [(cx + 150 * s, 360 * s), (cx + 120 * s, 520 * s), (px + 10 * s, py + 40 * s)] if phone else []

    def shape(dr, col, grow=0):
        g = grow
        dr.ellipse((head_c[0] - hr - g, head_c[1] - hr * 1.12 - g, head_c[0] + hr + g, head_c[1] + hr * 1.12 + g), fill=col)
        dr.rectangle((neck[0] - g, neck[1] - g, neck[2] + g, neck[3] + g), fill=col)
        dr.rounded_rectangle((sh[0] - g, sh[1] - g, sh[2] + g, sh[3] + g), 90 * s, fill=col)
        dr.polygon([(x + (g if x > cx else -g), y) for x, y in body], fill=col)
        if arm:
            dr.line(arm, fill=col, width=int(62 * s + 2 * g), joint="curve")
            dr.ellipse((px - 34 * s - g, py - 20 * s - g, px + 34 * s + g, py + 58 * s + g), fill=col)
    # rim light: lighter copy shifted toward the light, then the dark body on top
    rimimg = Image.new("RGBA", img.size, (0, 0, 0, 0))
    shape(ImageDraw.Draw(rimimg), rim + (255,), grow=int(5 * s))
    rimimg = _blur(rimimg, 3 * s)
    img.alpha_composite(rimimg, (int(rim_side * 6 * s), int(-3 * s)))
    shape(d, (8, 9, 14, 255))
    img = _blur(img, 1.2 * s)
    if phone and phone_on > 0:
        g = _glow((int(380 * s), int(380 * s)), PHONE_BLUE, int(150 * phone_on))
        img.alpha_composite(g, (int(px - g.width / 2), int(py - g.height / 2 - 20 * s)))
        # faint light on the face from the screen
        fg = _glow((int(150 * s), int(170 * s)), (120, 160, 230), int(70 * phone_on))
        img.alpha_composite(fg, (int(head_c[0] - fg.width / 2 + 20 * s), int(head_c[1] - fg.height / 2 + 15 * s)))
        pd = ImageDraw.Draw(img)
        pd.rounded_rectangle((px - 22 * s, py - 38 * s, px + 22 * s, py + 38 * s), 8 * s, fill=(170, 205, 255, int(255 * phone_on)))
    return img, (px, py)


# ------------------------------------------------------------------ static sets (cached)
@lru_cache(maxsize=8)
def set_bedroom(W, H):
    img = _vgrad(W, H, (10, 13, 22), (4, 5, 9)).convert("RGBA")
    d = ImageDraw.Draw(img)
    # window with night sky (rain is animated on top)
    wx0, wy0, wx1, wy1 = W * 0.08, H * 0.10, W * 0.62, H * 0.46
    sky = _vgrad(int(wx1 - wx0), int(wy1 - wy0), (26, 36, 62), (12, 16, 30)).convert("RGBA")
    img.alpha_composite(sky, (int(wx0), int(wy0)))
    rng = np.random.default_rng(4)
    x = wx0
    while x < wx1:                                         # distant buildings with a few lit windows
        bw = rng.uniform(50, 120)
        bh = rng.uniform(0.15, 0.45) * (wy1 - wy0)
        d.rectangle((x, wy1 - bh, min(wx1, x + bw), wy1), fill=(8, 10, 18))
        for yy in np.arange(wy1 - bh + 12, wy1 - 10, 26):
            for xx in np.arange(x + 8, min(wx1, x + bw) - 10, 20):
                if rng.random() < 0.08:
                    d.rectangle((xx, yy, xx + 8, yy + 11), fill=(120, 100, 60))
        x += bw + 6
    d.rectangle((wx0, wy0, wx1, wy1), outline=(20, 22, 30), width=18)
    d.line([((wx0 + wx1) / 2, wy0), ((wx0 + wx1) / 2, wy1)], fill=(20, 22, 30), width=12)
    d.line([(wx0, (wy0 + wy1) / 2), (wx1, (wy0 + wy1) / 2)], fill=(20, 22, 30), width=12)
    # bed (right) and nightstand (left-centre)
    d.rounded_rectangle((W * 0.42, H * 0.58, W * 1.1, H * 0.78), 40, fill=(22, 26, 38))
    d.rounded_rectangle((W * 0.47, H * 0.53, W * 0.80, H * 0.61), 40, fill=(34, 38, 52))       # pillow
    d.polygon([(W * 0.42, H * 0.66), (W * 1.1, H * 0.62), (W * 1.1, H * 0.80), (W * 0.42, H * 0.80)], fill=(26, 30, 44))  # duvet
    d.rectangle((W * 0.05, H * 0.62, W * 0.38, H * 0.64), fill=(30, 24, 22))                   # nightstand top
    d.rectangle((W * 0.07, H * 0.64, W * 0.36, H * 0.86), fill=(18, 14, 14))
    d.rectangle((0, H * 0.86, W, H), fill=(8, 8, 12))
    return _blur(img, 1.5)


@lru_cache(maxsize=8)
def set_hallway(W, H):
    img = _vgrad(W, H, (12, 14, 22), (5, 6, 10)).convert("RGBA")
    d = ImageDraw.Draw(img)
    vx, vy = W * 0.52, H * 0.42                             # vanishing point
    d.polygon([(0, H * 0.83), (W, H * 0.83), (vx + W * 0.10, vy + H * 0.12), (vx - W * 0.10, vy + H * 0.12)], fill=(14, 13, 16))  # floor
    d.polygon([(0, 0), (W, 0), (vx + W * 0.10, vy - H * 0.13), (vx - W * 0.10, vy - H * 0.13)], fill=(9, 10, 15))                 # ceiling
    d.polygon([(0, 0), (vx - W * 0.10, vy - H * 0.13), (vx - W * 0.10, vy + H * 0.12), (0, H * 0.83)], fill=(18, 20, 30))         # left wall
    d.polygon([(W, 0), (vx + W * 0.10, vy - H * 0.13), (vx + W * 0.10, vy + H * 0.12), (W, H * 0.83)], fill=(15, 16, 24))          # right wall
    # end door
    d.rectangle((vx - W * 0.07, vy - H * 0.10, vx + W * 0.07, vy + H * 0.12), fill=(26, 20, 18))
    d.rectangle((vx - W * 0.07, vy + H * 0.115, vx + W * 0.07, vy + H * 0.12), fill=(140, 110, 70))  # light under door
    # floor boards converging
    for k in np.linspace(-1, 1, 9):
        d.line([(vx + k * W * 0.10, vy + H * 0.12), (W / 2 + k * W * 0.9, H * 0.83)], fill=(20, 18, 22), width=3)
    return _blur(img, 1.2)


def hallway_windows(W, H):
    """Window panes on the left wall (perspective quads) - returns list of polygons."""
    vx, vy = W * 0.52, H * 0.42
    out = []
    for a, b in ((0.02, 0.30), (0.38, 0.62)):
        def p(u, v):
            x = lerp(0, vx - W * 0.10, u)
            top = lerp(H * 0.10, vy - H * 0.10, u)
            bot = lerp(H * 0.55, vy + H * 0.05, u)
            return (x, lerp(top, bot, v))
        out.append([p(a, 0), p(b, 0), p(b, 1), p(a, 1)])
    return out


@lru_cache(maxsize=8)
def set_door(W, H):
    img = _vgrad(W, H, (16, 14, 14), (6, 6, 8)).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle((W * 0.10, 0, W * 0.98, H * 0.92), fill=(42, 30, 24))                 # door leaf
    rng = np.random.default_rng(8)
    for i in range(70):                                                                # wood grain
        x = rng.uniform(W * 0.10, W * 0.98)
        d.line([(x, 0), (x + rng.uniform(-20, 20), H * 0.92)], fill=(36 + rng.integers(0, 10), 26, 20), width=int(rng.integers(2, 6)))
    for (x0, y0, x1, y1) in ((0.18, 0.05, 0.88, 0.40), (0.18, 0.47, 0.88, 0.86)):     # panels
        d.rectangle((W * x0, H * y0, W * x1, H * y1), outline=(28, 20, 16), width=14)
        d.rectangle((W * x0 + 14, H * y0 + 14, W * x1 - 14, H * y1 - 14), outline=(56, 42, 32), width=4)
    d.rectangle((0, 0, W * 0.10, H), fill=(14, 13, 15))                                # frame / wall
    d.rectangle((0, H * 0.92, W, H), fill=(10, 9, 10))                                 # floor
    return _blur(img, 1.0)


def door_handle(W, H, angle, lit=1.0):
    """Lever handle + escutcheon, rotated by `angle` degrees (0 = horizontal, positive = pressed down)."""
    s = W / 1080
    plate = Image.new("RGBA", (int(160 * s), int(420 * s)), (0, 0, 0, 0))
    d = ImageDraw.Draw(plate)
    d.rounded_rectangle((0, 0, plate.width - 1, plate.height - 1), int(40 * s), fill=(120, 104, 80, 255))
    d.rounded_rectangle((8 * s, 8 * s, plate.width - 9 * s, plate.height - 9 * s), int(36 * s), outline=(170, 150, 115, 255), width=int(4 * s))
    d.ellipse((plate.width / 2 - 22 * s, 290 * s, plate.width / 2 + 22 * s, 334 * s), fill=(20, 16, 12, 255))       # keyhole
    d.polygon([(plate.width / 2 - 8 * s, 320 * s), (plate.width / 2 + 8 * s, 320 * s), (plate.width / 2 + 4 * s, 370 * s), (plate.width / 2 - 4 * s, 370 * s)], fill=(20, 16, 12, 255))
    C = int(640 * s)                                   # square canvas, pivot at the centre
    lever = Image.new("RGBA", (2 * C, 2 * C), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lever)
    ld.ellipse((C - 60 * s, C - 60 * s, C + 60 * s, C + 60 * s), fill=(150, 132, 100, 255))
    ld.rounded_rectangle((C - 540 * s, C - 26 * s, C + 10 * s, C + 26 * s), int(26 * s), fill=(160, 140, 106, 255))
    ld.line([(C - 530 * s, C - 16 * s), (C - 10 * s, C - 16 * s)], fill=(225, 210, 170, 200), width=int(6 * s))
    lever = lever.rotate(angle, Image.Resampling.BICUBIC)   # lever points left; positive angle = pressed down
    if lit < 1:
        lever = ImageEnhance.Brightness(lever).enhance(lit)
        plate = ImageEnhance.Brightness(plate).enhance(lit)
    return plate, lever


# ------------------------------------------------------------------ phone UI
@lru_cache(maxsize=64)
def _font(name, size):
    return S.font(name, size)


def phone_ui(W, H, mode, t, p):
    """Full-frame phone held in a dark hand. mode: incoming | call | clock | voicemail | missed."""
    s = W / 1080
    pw, ph = int(760 * s), int(1520 * s)
    img = Image.new("RGBA", (pw + 80, ph + 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ox, oy = 40, 40
    d.rounded_rectangle((ox, oy, ox + pw, oy + ph), int(110 * s), fill=(14, 14, 18, 255))           # body
    sx0, sy0, sx1, sy1 = ox + 22 * s, oy + 22 * s, ox + pw - 22 * s, oy + ph - 22 * s
    scr = _vgrad(int(sx1 - sx0), int(sy1 - sy0), (24, 30, 52), (8, 10, 20)).convert("RGBA")
    mask = Image.new("L", scr.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, scr.width - 1, scr.height - 1), int(90 * s), fill=255)
    sd = ImageDraw.Draw(scr)
    cw = scr.width
    f_small, f_mid, f_big, f_huge = _font(S.FONT_LABEL, int(36 * s)), _font(S.FONT_SEMI, int(52 * s)), _font(S.FONT_HEAD, int(78 * s)), _font(S.FONT_TITLE, int(200 * s))

    def ctext(y, txt, fnt, col=(240, 244, 255, 255)):
        sd.text(((cw - fnt.getlength(txt)) / 2, y), txt, font=fnt, fill=col)
    sd.text((48 * s, 30 * s), p.get("status_time", "03:00"), font=f_small, fill=(230, 230, 240, 255))
    sd.rounded_rectangle((cw - 120 * s, 38 * s, cw - 60 * s, 66 * s), int(6 * s), outline=(230, 230, 240, 255), width=int(3 * s))
    sd.rectangle((cw - 115 * s, 43 * s, cw - 92 * s, 61 * s), fill=(230, 80, 70, 255))
    name, number = p.get("name", "Moi"), p.get("number", "06 39 98 47 12")
    if mode in ("incoming", "call"):
        ctext(200 * s, "Appel entrant" if mode == "incoming" else "Appel en cours", f_mid, (180, 190, 215, 255))
        # avatar
        r = 120 * s
        cy = 470 * s
        sd.ellipse((cw / 2 - r, cy - r, cw / 2 + r, cy + r), fill=(60, 70, 100, 255))
        sd.ellipse((cw / 2 - r * 0.38, cy - r * 0.62, cw / 2 + r * 0.38, cy + r * 0.12), fill=(140, 150, 180, 255))
        sd.pieslice((cw / 2 - r * 0.75, cy + r * 0.2, cw / 2 + r * 0.75, cy + r * 1.5), 180, 360, fill=(140, 150, 180, 255))
        ctext(660 * s, name, f_big)
        ctext(770 * s, number, f_mid, (200, 210, 235, 255))
        if p.get("label"):
            lab = p["label"]
            lw = f_small.getlength(lab) + 50 * s
            sd.rounded_rectangle(((cw - lw) / 2, 860 * s, (cw + lw) / 2, 920 * s), int(30 * s), fill=(200, 40, 50, 230))
            ctext(866 * s, lab, f_small, (255, 255, 255, 255))
        if mode == "incoming":
            pulse = 0.5 + 0.5 * math.sin(t * 6)
            for bx, col, ic in ((cw * 0.25, (220, 60, 60), "decline"), (cw * 0.75, (60, 200, 110), "accept")):
                R = 70 * s * (1 + (0.12 * pulse if ic == "accept" else 0))
                if ic == "accept":
                    sd.ellipse((bx - R * 1.5, 1180 * s - R * 1.5, bx + R * 1.5, 1180 * s + R * 1.5), fill=col + (int(60 * pulse),))
                sd.ellipse((bx - R, 1180 * s - R, bx + R, 1180 * s + R), fill=col + (255,))
                sd.arc((bx - R * 0.5, 1180 * s - R * 0.45, bx + R * 0.5, 1180 * s + R * 0.55), 200 if ic == "accept" else 20, 340 if ic == "accept" else 160,
                       fill=(255, 255, 255, 255), width=int(14 * s))
        else:
            el = int(p.get("timer_from", 0) + t)
            ctext(860 * s, f"{el // 60:02d}:{el % 60:02d}", f_mid, (120, 220, 150, 255))
            # live voice waveform
            n = 28
            for i in range(n):
                x = cw * 0.15 + i * cw * 0.7 / (n - 1)
                a = (0.25 + 0.75 * abs(math.sin(t * 9 + i * 0.7) * math.sin(t * 3.1 + i * 0.25))) * p.get("voice_level", 1.0)
                hgt = 10 * s + a * 120 * s
                sd.rounded_rectangle((x - 7 * s, 1060 * s - hgt / 2, x + 7 * s, 1060 * s + hgt / 2), int(7 * s), fill=(120, 170, 255, 255))
            sd.ellipse((cw / 2 - 70 * s, 1250 * s - 70 * s, cw / 2 + 70 * s, 1250 * s + 70 * s), fill=(220, 60, 60, 255))
    elif mode == "clock":
        tm = p.get("times", [[0, "03:04"]])
        cur = tm[0][1]
        for k in tm:
            if t >= k[0]:
                cur = k[1]
        ctext(180 * s, p.get("date", "mardi 13 novembre"), f_mid, (200, 205, 225, 255))
        ctext(250 * s, cur, f_huge)
        if p.get("note"):
            ctext(560 * s, p["note"], f_small, (255, 120, 110, 255))
    elif mode in ("voicemail", "missed"):
        ctext(200 * s, "Nouveau message vocal" if mode == "voicemail" else "Appel manqué", f_mid, (180, 190, 215, 255))
        ctext(300 * s, name, f_big)
        ctext(410 * s, number, f_mid, (200, 210, 235, 255))
        card_y = 600 * s
        sd.rounded_rectangle((60 * s, card_y, cw - 60 * s, card_y + 330 * s), int(40 * s), fill=(34, 40, 66, 255))
        prog = min(1.0, max(0.0, (t - p.get("play_at", 0.5)) / p.get("play_len", 6.0)))
        n = 34
        for i in range(n):
            x = 120 * s + i * (cw - 240 * s) / (n - 1)
            amp = abs(math.sin(i * 1.7) * math.cos(i * 0.43)) * 0.8 + 0.2
            hgt = 12 * s + amp * 110 * s
            col = (130, 180, 255, 255) if i / n <= prog else (90, 100, 130, 255)
            sd.rounded_rectangle((x - 6 * s, card_y + 140 * s - hgt / 2, x + 6 * s, card_y + 140 * s + hgt / 2), int(6 * s), fill=col)
        el = prog * p.get("msg_len", 7)
        sd.text((120 * s, card_y + 240 * s), f"0:{int(el):02d}", font=f_small, fill=(200, 205, 225, 255))
        sd.text((cw - 200 * s, card_y + 240 * s), f"0:{int(p.get('msg_len', 7)):02d}", font=f_small, fill=(200, 205, 225, 255))
        if p.get("subtitle"):
            ctext(1000 * s, p["subtitle"], f_small, (255, 120, 110, 255))
    scr.putalpha(ImageChops.multiply(scr.getchannel("A"), mask))
    img.alpha_composite(scr, (int(sx0), int(sy0)))
    # glass reflection
    ref = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(ref).polygon([(ox + pw * 0.55, oy), (ox + pw * 0.85, oy), (ox + pw * 0.25, oy + ph), (ox - pw * 0.05, oy + ph)], fill=(255, 255, 255, 14))
    img.alpha_composite(ref)
    return img


@lru_cache(maxsize=16)
def hand_under_phone(W, H, img_w, img_h):
    """Dark fingers holding the phone from below/sides (silhouette, keeps it human)."""
    s = W / 1080
    hand = Image.new("RGBA", (img_w + 200, img_h + 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(hand)
    bx, by = 100, 0
    col = (16, 14, 16, 255)
    for k in range(3):                                                                                   # fingertips on the left edge
        y = by + img_h * (0.60 + k * 0.075)
        d.rounded_rectangle((bx - 30 * s, y, bx + 46 * s, y + 62 * s), int(31 * s), fill=col)
    d.rounded_rectangle((bx + img_w - 40 * s, by + img_h * 0.66, bx + img_w + 40 * s, by + img_h * 0.86), int(40 * s), fill=col)  # thumb
    return _blur(hand, 2), bx


# ------------------------------------------------------------------ photos (Ken Burns) and atmospheric cards
@lru_cache(maxsize=12)
def photo_canvas(path, W, H, margin=1.22):
    """Image prepared to cover a (W, H)*margin canvas without distortion. Small or very wide images are
    shown whole (fit) over a darkened, blurred copy of themselves (intentional, documented choice)."""
    im = Image.open(path).convert("RGB")
    CW, CH = int(W * margin), int(H * margin)
    cover = max(CW / im.width, CH / im.height)
    if cover <= 2.2:
        r = im.resize((max(CW, int(im.width * cover)), max(CH, int(im.height * cover))), Image.Resampling.LANCZOS)
        x0, y0 = (r.width - CW) // 2, (r.height - CH) // 2
        return r.crop((x0, y0, x0 + CW, y0 + CH)), "cover"
    bg = im.resize((max(CW, int(im.width * cover)), max(CH, int(im.height * cover))), Image.Resampling.BILINEAR)
    x0, y0 = (bg.width - CW) // 2, (bg.height - CH) // 2
    bg = ImageEnhance.Brightness(_blur(bg.crop((x0, y0, x0 + CW, y0 + CH)), 30)).enhance(0.45)
    fit = min(CW * 0.96 / im.width, CH * 0.62 / im.height)
    fg = im.resize((int(im.width * fit), int(im.height * fit)), Image.Resampling.LANCZOS)
    bg.paste(fg, ((CW - fg.width) // 2, (CH - fg.height) // 2))
    return bg, "fit"


GRADES = {"cold": ((40, 70, 120), 0.10, 0.80), "warm": ((150, 100, 50), 0.10, 0.95), "neutral": ((0, 0, 0), 0.0, 1.0),
          "night": ((20, 40, 90), 0.18, 0.65)}


@lru_cache(maxsize=12)
def photo_graded(path, W, H, grade, saturation):
    can, mode = photo_canvas(path, W, H)
    tint, amt, _ = GRADES.get(grade, GRADES["neutral"])
    if abs(saturation - 1) > 0.01:
        can = ImageEnhance.Color(can).enhance(saturation)
    if amt:
        can = Image.blend(can, Image.new("RGB", can.size, tint), amt)
    return can.convert("RGBA"), mode


def _photo(P, W, H, t, dur):
    can, mode = photo_graded(P["image"], W, H, P.get("grade", "neutral"), round(P.get("saturation", 1.0), 2))
    kb = P.get("kb", {})
    lin = min(1.0, t / max(0.1, dur))
    k = 0.75 * lin + 0.25 * ease_in_out_cubic(lin)        # nearly linear: no frozen first/last second
    z = lerp(kb.get("z0", 1.0), kb.get("z1", 1.12), k)
    hh = P.get("handheld", 0.0)
    cx = (lerp(kb.get("x0", 0.5), kb.get("x1", 0.5), k) + math.sin(t * 0.9 + 1.3) * 0.004 * hh) * can.width
    cy = (lerp(kb.get("y0", 0.5), kb.get("y1", 0.5), k) + math.cos(t * 0.7) * 0.004 * hh) * can.height
    vw, vh = W * 1.0 / z, H * 1.0 / z
    vw, vh = min(vw, can.width), min(vh, can.height)
    x0 = min(max(0, cx - vw / 2), can.width - vw)
    y0 = min(max(0, cy - vh / 2), can.height - vh)
    return can.resize((W, H), Image.Resampling.BILINEAR, box=(x0, y0, x0 + vw, y0 + vh))


@lru_cache(maxsize=4)
def _fog_layers(W, H, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for k in range(3):
        img = Image.new("RGBA", (W * 2, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for _ in range(14):
            x, y = rng.uniform(0, W * 2), rng.uniform(H * 0.1, H * 0.95)
            rx, ry = rng.uniform(200, 520), rng.uniform(80, 220)
            d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=(150, 165, 200, int(rng.uniform(10, 26))))
        out.append(_blur(img, 60))
    return out


def _atmos(P, W, H, t):
    top, bot = {"mystery": ((14, 18, 34), (2, 3, 8)), "history": ((40, 28, 18), (8, 6, 4)), "science": ((6, 20, 40), (1, 4, 12)),
                "geography": ((10, 30, 44), (2, 8, 14))}.get(P.get("palette", "mystery"), ((14, 18, 34), (2, 3, 8)))
    f = _vgrad(W, H, top, bot).convert("RGBA")
    for i, lay in enumerate(_fog_layers(W, H)):
        off = int((t * (45 + 30 * i)) % W)
        f.alpha_composite(lay.crop((off, 0, off + W, H)))
    rng = np.random.default_rng(5)
    pts = rng.uniform(0, 1, (60, 3))
    d = ImageDraw.Draw(f)
    for x, y, sp in pts:                                    # slow floating dust
        yy = (y - t * 0.03 * (0.5 + sp)) % 1.0
        x = (x + 0.01 * math.sin(t * 0.8 + sp * 9)) % 1.0
        a = int(60 + 120 * sp)
        r = 1.5 + 2.5 * sp
        d.ellipse((x * W - r, yy * H - r, x * W + r, yy * H + r), fill=(220, 225, 255, a))
    return f


# ------------------------------------------------------------------ frame driver
def noir_frames(spec, W, H, fps, times=None):
    sh = spec["shot"]
    P = dict(spec.get("noir", {}))
    N = spec["frames"]
    P["_dur"] = N / fps
    grains = grain_bank(W, H)
    vig = vignette(W, H, P.get("vignette", 0.8))
    rng = np.random.default_rng(spec.get("id", 0))
    for i, t in enumerate(times if times is not None else [k / fps for k in range(N)]):
        f = _draw_shot(sh, P, W, H, t)
        # lightning: white-blue flash, brightens everything briefly
        lf = 0.0
        for lt in P.get("lightning", []):
            dt = t - lt
            if 0 <= dt < 0.45:
                lf = max(lf, (1 - dt / 0.45) * (0.75 if dt > 0.08 else 1.0) * (0.6 if 0.1 < dt < 0.16 else 1.0))
        if lf > 0:
            fl = Image.new("RGBA", f.size, (190, 205, 255, int(110 * lf)))
            f.alpha_composite(fl)
        # camera: slow push-in + handheld drift + shake impulses (a photo shot already moves inside _photo)
        cam_needed = sh != "photo" or bool(P.get("shake")) or bool(P.get("zoom"))
        z = _keys(P.get("zoom", []), t, 1.0) * (1 + 0.02 * P.get("handheld", 1.0))
        cx, cy = P.get("focus", (0.5, 0.5))
        hx = math.sin(t * 0.9 + 1.3) * 0.004 * P.get("handheld", 1.0) + math.sin(t * 2.3) * 0.002 * P.get("handheld", 1.0)
        hy = math.cos(t * 0.7) * 0.004 * P.get("handheld", 1.0)
        shk = 0.0
        for a0, a1, amp in P.get("shake", []):
            if a0 <= t < a1:
                shk = max(shk, amp * (1 - (t - a0) / (a1 - a0)))
        hx += math.sin(t * 73) * 0.012 * shk
        hy += math.cos(t * 61) * 0.012 * shk
        z = max(z, 1.0 + 0.025 * (shk + P.get("handheld", 1.0)))
        cw_, ch_ = W / z, H / z
        x0 = min(max(0, (cx + hx) * W - cw_ / 2), W - cw_)
        y0 = min(max(0, (cy + hy) * H - ch_ / 2), H - ch_)
        if cam_needed:
            f = f.resize((W, H), Image.Resampling.BILINEAR, box=(x0, y0, x0 + cw_, y0 + ch_))
        # colour grade: cool, low saturation; flicker (photos are graded once, in photo_canvas)
        fl = 1 + P.get("flicker", 0.0) * (math.sin(t * 37) * 0.5 + math.sin(t * 23 + 1) * 0.5) * 0.08
        sat = 1.0 if sh == "photo" else P.get("saturation", 0.75)
        bright = _keys(P.get("brightness", []), t, 1.0) * fl
        g = f
        if abs(sat - 1) > 0.01:
            g = ImageEnhance.Color(g.convert("RGB")).enhance(sat).convert("RGBA")
        if abs(bright - 1) > 0.005:
            g = ImageEnhance.Brightness(g.convert("RGB")).enhance(bright).convert("RGBA")
        if g.mode != "RGBA":
            g = g.convert("RGBA")
        g.alpha_composite(vig)
        if P.get("grain", 0.35) > 0.01:
            gl = grain_rgba(W, H, round(P.get("grain", 0.35), 2))
            g.alpha_composite(gl[i % len(gl)])
        g = _intro(g, P.get("intro"), t, W, H)
        # fade from/to black
        fb = 0.0
        for a0, a1, v0, v1 in P.get("fade", []):
            if a0 <= t <= a1:
                fb = lerp(v0, v1, (t - a0) / max(1e-6, a1 - a0))
        if fb > 0:
            g.alpha_composite(Image.new("RGBA", g.size, (0, 0, 0, int(255 * fb))))
        for c in P.get("texts", []):
            if c["t_in"] <= t < c.get("t_out", 1e9):
                _draw_text(g, W, H, c, t)
        yield g


INTRO_LEN = 0.38


def _intro(g, kind, t, W, H):
    """Short transition at the start of a scene (the cut itself stays frame-exact)."""
    if not kind or t >= INTRO_LEN:
        return g
    k = 1 - t / INTRO_LEN                      # 1 -> 0
    if kind == "flash":
        g.alpha_composite(Image.new("RGBA", g.size, (255, 255, 255, int(230 * k ** 2))))
    elif kind == "punch":
        z = 1 + 0.14 * k ** 2
        cw, ch = W / z, H / z
        g = g.resize((W, H), Image.Resampling.BILINEAR, box=((W - cw) / 2, (H - ch) / 2, (W + cw) / 2, (H + ch) / 2))
    elif kind == "blur":
        g = g.filter(ImageFilter.GaussianBlur(18 * k))
    elif kind == "leak":
        leak = _leak_layer(W, H)
        off = int((1 - k) * W * 1.4) - int(W * 0.7)
        lay = Image.new("RGBA", g.size, (0, 0, 0, 0))
        lay.alpha_composite(leak, (off, 0))
        a = lay.getchannel("A").point(lambda v: int(v * min(1.0, k * 1.6)))
        lay.putalpha(a)
        g.alpha_composite(lay)
    elif kind == "glitch":
        arr = np.array(g)
        rng = np.random.default_rng(int(t * 1000))
        for _ in range(int(10 * k) + 1):
            y0 = rng.integers(0, H - 20)
            hgt = rng.integers(8, 60)
            arr[y0:y0 + hgt] = np.roll(arr[y0:y0 + hgt], int(rng.integers(-60, 60) * k), axis=1)
        arr[..., 0] = np.roll(arr[..., 0], int(12 * k), axis=1)          # red/blue split
        arr[..., 2] = np.roll(arr[..., 2], -int(12 * k), axis=1)
        g = Image.fromarray(arr, "RGBA")
    return g


@lru_cache(maxsize=4)
def _leak_layer(W, H):
    """Warm light leak (orange -> magenta), a soft diagonal band."""
    img = Image.new("RGBA", (int(W * 0.9), H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, col in enumerate([(255, 170, 60), (255, 110, 80), (230, 80, 160)]):
        x = img.width * (0.2 + 0.25 * i)
        d.polygon([(x - 160, 0), (x + 160, 0), (x + 60, H), (x - 260, H)], fill=col + (150,))
    return _blur(img, 90)


def _draw_text(frame, W, H, c, t):
    k = min(1.0, (t - c["t_in"]) / c.get("fade", 0.35))
    ko = min(1.0, (c.get("t_out", 1e9) - t) / 0.3)
    a = max(0.0, min(k, ko))
    size = int(c.get("size", 84) * W / 1080)
    ar = S.has_arabic(c["text"])
    fnt = _font((S.FONT_AR_TITLE if ar else S.FONT_TITLE) if c.get("bold", True) else (S.FONT_AR_BODY if ar else S.FONT_SEMI), size)
    kw = S.text_kwargs(c["text"])
    from . import overlays as O
    lines = O.wrap(c["text"], fnt, W * 0.86)
    lh = int(size * (1.45 if ar else 1.15))
    img = Image.new("RGBA", (W, lh * len(lines) + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for j, l in enumerate(lines):
        x = (W - fnt.getlength(l, **kw)) / 2
        d.text((x, 10 + j * lh - (size * 0.25 if ar else 0)), l, font=fnt, fill=tuple(c.get("color", (255, 255, 255))) + (255,),
               stroke_width=max(2, size // 22), stroke_fill=(0, 0, 0, 255), **kw)
    if c.get("glow"):
        gl = _blur(img, 14)
        img = Image.alpha_composite(gl, img)
    sc = 1 + c.get("grow", 0.06) * (t - c["t_in"])
    if abs(sc - 1) > 0.002:
        img = img.resize((int(img.width * sc), int(img.height * sc)), Image.Resampling.BILINEAR)
    if a < 1:
        img.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    frame.alpha_composite(img, (int(W / 2 - img.width / 2), int(c["y"] * H - img.height / 2)))


@lru_cache(maxsize=24)
def _door_strip(W, H, feet20):
    """Light under the door, with the shadow of two feet (feet20 = 0..20 opacity steps)."""
    strip = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(strip)
    sd.rectangle((W * 0.10, H * 0.915, W * 0.98, H * 0.925), fill=(230, 190, 120, 255))
    if feet20 > 0:
        for fx in (0.42, 0.62):
            sd.rectangle((W * fx, H * 0.915, W * (fx + 0.1), H * 0.925), fill=(10, 8, 6, int(255 * feet20 / 20)))
    return Image.alpha_composite(strip, _blur(strip, 18))


@lru_cache(maxsize=2)
def _door_coldlight(W, H):
    lt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(lt).polygon([(0, 0), (W * 0.5, 0), (W, H * 0.7), (W * 0.6, H)], fill=(80, 100, 150, 30))
    return _blur(lt, 40)


@lru_cache(maxsize=2)
def _phone_bg(W, H):
    return ImageEnhance.Brightness(_blur(set_bedroom(W, H), 22)).enhance(0.6)


def _draw_shot(sh, P, W, H, t):
    if sh.startswith("mg_"):
        from . import motion
        return motion.draw(sh, P, W, H, t, P.get("_dur", 5.0))
    if sh == "photo":
        return _photo(P, W, H, t, P.get("_dur", 5.0))
    if sh == "atmos":
        return _atmos(P, W, H, t)
    if sh == "bedroom":
        f = set_bedroom(W, H).copy()
        box = (W * 0.08 + 18, H * 0.10 + 18, W * 0.62 - 18, H * 0.46 - 18)
        draw_rain(f, box, t, seed=1, alpha=0.8)
        f.alpha_composite(glass_drops(int(box[2] - box[0]), int(box[3] - box[1]), 1), (int(box[0]), int(box[1])))
        # alarm clock (red digits)
        ck = Image.new("RGBA", (int(W * 0.15), int(H * 0.04)), (0, 0, 0, 0))
        cd = ImageDraw.Draw(ck)
        cd.rounded_rectangle((0, 0, ck.width - 1, ck.height - 1), 16, fill=(12, 10, 10, 255))
        fnt = _font(S.FONT_TITLE, int(H * 0.027))
        txt = P.get("clock", "03:00")
        cd.text(((ck.width - fnt.getlength(txt)) / 2, ck.height * 0.06), txt, font=fnt, fill=(255, 50, 40, 255))
        f.alpha_composite(_glow((ck.width, ck.height), (255, 40, 30), 70), (int(W * 0.07 - ck.width / 2), int(H * 0.62 - ck.height * 1.5)))
        f.alpha_composite(ck, (int(W * 0.07), int(H * 0.62 - ck.height)))
        # phone on the nightstand: vibrates while ringing, light pulses on the ceiling/wall
        ring = any(a <= t < b for a, b in P.get("ringing", []))
        jx = math.sin(t * 90) * 3 if ring and (t % 0.8) < 0.45 else 0
        pulse = (0.65 + 0.35 * math.sin(t * 7)) if ring else 0.0
        phx, phy = W * 0.31 + jx, H * 0.615
        if pulse > 0:
            g = _glow((int(W * 0.55), int(W * 0.40)), PHONE_BLUE, int(120 * pulse))
            f.alpha_composite(g, (int(phx - g.width / 2), int(phy - g.height / 2 - 40)))
        ph = Image.new("RGBA", (190, 90), (0, 0, 0, 0))
        pd = ImageDraw.Draw(ph)
        pd.rounded_rectangle((0, 20, 189, 80), 16, fill=(10, 10, 12, 255))
        if ring:
            pd.rounded_rectangle((8, 26, 181, 74), 12, fill=(150, 190, 255, 255))
        f.alpha_composite(ph, (int(phx - 95), int(phy - 70)))
        if P.get("man"):
            m, _ = silhouette(int(H * 0.36), "sit", phone=False, t=t)
            f.alpha_composite(m, (int(W * 0.62 - m.width / 2), int(H * 0.40)))
        return f
    if sh == "man_bed":
        f = set_bedroom(W, H).copy()
        box = (W * 0.08 + 18, H * 0.10 + 18, W * 0.62 - 18, H * 0.46 - 18)
        draw_rain(f, box, t, seed=2, alpha=0.8)
        f.alpha_composite(glass_drops(int(box[2] - box[0]), int(box[3] - box[1]), 2), (int(box[0]), int(box[1])))
        f = _blur(f, 5)                                                     # shallow depth of field: room soft, man sharp
        m, (px, py) = silhouette(int(H * 0.62), "sit", rim=(110, 140, 210), rim_side=-1, phone=True,
                                 phone_on=_keys(P.get("phone_on", []), t, 1.0), t=t)
        mx, my = W * 0.55 - m.width / 2, H * 0.30
        f.alpha_composite(m, (int(mx), int(my)))
        return f
    if sh == "phone":
        f = _phone_bg(W, H).copy()
        ui = phone_ui(W, H, P.get("mode", "incoming"), t, P)
        sc = P.get("phone_scale", 1.0) * _keys(P.get("phone_zoom", []), t, 1.0)
        if abs(sc - 1) > 0.002:
            ui = ui.resize((int(ui.width * sc), int(ui.height * sc)), Image.Resampling.BICUBIC)
        ring = any(a <= t < b for a, b in P.get("ringing", []))
        jx = math.sin(t * 90) * 6 if ring and (t % 0.8) < 0.45 else 0
        x = W / 2 - ui.width / 2 + jx
        y = H * P.get("phone_y", 0.47) - ui.height / 2
        g = _glow((int(ui.width * 0.9), int(ui.height * 0.75)), PHONE_BLUE, 70)
        f.alpha_composite(g, (int(W / 2 - g.width / 2), int(y + ui.height / 2 - g.height / 2)))
        f.alpha_composite(ui, (int(x), int(y)))
        hand, bx = hand_under_phone(W, H, ui.width, ui.height)
        f.alpha_composite(hand, (int(x - bx), int(y)))
        return f
    if sh == "hallway":
        f = set_hallway(W, H).copy()
        lf = 0.0
        for lt in P.get("lightning", []):
            if 0 <= t - lt < 0.45:
                lf = max(lf, 1 - (t - lt) / 0.45)
        for poly in hallway_windows(W, H):
            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            box = (min(xs), min(ys), max(xs), max(ys))
            lay = Image.new("RGBA", f.size, (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ld.polygon(poly, fill=(30 + int(150 * lf), 40 + int(160 * lf), 70 + int(170 * lf), 255))
            draw_rain(lay, box, t, seed=int(box[0]) % 7, alpha=0.9)
            msk = Image.new("L", f.size, 0)
            ImageDraw.Draw(msk).polygon(poly, fill=255)
            f.paste(lay, (0, 0), msk)
            ImageDraw.Draw(f).line(poly + [poly[0]], fill=(10, 10, 14, 255), width=12)
            # window light falling on the floor
            fl = Image.new("RGBA", f.size, (0, 0, 0, 0))
            ImageDraw.Draw(fl).polygon([(poly[3][0] + 80, H * 0.86), (poly[2][0] + 140, H * 0.80), (poly[2][0] + 260, H * 0.86)],
                                       fill=(90, 110, 160, int(40 + 120 * lf)))
            f.alpha_composite(_blur(fl, 20))
        m, _ = silhouette(int(H * P.get("man_h", 0.52)), "stand", rim=(100, 125, 190), rim_side=-1, phone=True, t=t)
        mx = W * P.get("man_x", 0.56) - m.width / 2
        f.alpha_composite(m, (int(mx), int(H * 0.83 - m.height)))
        return f
    if sh == "door":
        f = set_door(W, H).copy()
        feet = _keys(P.get("feet", []), t, 0.0)
        f.alpha_composite(_door_strip(W, H, int(round(feet * 20))))
        ang = _keys(P.get("handle", []), t, 0.0)
        ang += math.sin(t * 40) * 1.2 * _keys(P.get("handle_jitter", []), t, 0.0)
        plate, lever = door_handle(W, H, ang, P.get("handle_lit", 1.0))
        px, py = W * 0.70, H * 0.46
        f.alpha_composite(plate, (int(px - plate.width / 2), int(py - 110 * W / 1080)))
        s = W / 1080
        f.alpha_composite(lever, (int(px - lever.width / 2), int(py - lever.height / 2)))
        f.alpha_composite(_door_coldlight(W, H))
        if P.get("man"):
            m, _ = silhouette(int(H * 1.05), "recoil", rim=(100, 125, 190), rim_side=1, phone=True, t=t,
                              phone_on=_keys(P.get("phone_on", []), t, 1.0))
            mx = W * _keys(P.get("man_x", []), t, -0.2) - m.width / 2
            f.alpha_composite(m, (int(mx), int(H * 0.08)))
        return f
    if sh == "black":
        f = Image.new("RGBA", (W, H), (2, 2, 4, 255))
        ring = any(a <= t < b for a, b in P.get("ringing", []))
        if ring:
            pulse = 0.55 + 0.45 * math.sin(t * 7)
            g = _glow((int(W * 0.7), int(W * 0.7)), PHONE_BLUE, int(170 * pulse))
            f.alpha_composite(g, (int(W / 2 - g.width / 2), int(H * 0.42 - g.height / 2)))
            ph = Image.new("RGBA", (240, 470), (0, 0, 0, 0))
            pd = ImageDraw.Draw(ph)
            pd.rounded_rectangle((0, 0, 239, 469), 36, fill=(12, 12, 14, 255))
            pd.rounded_rectangle((10, 10, 229, 459), 30, fill=(140 + int(40 * pulse), 180 + int(40 * pulse), 255, 255))
            jx = math.sin(t * 90) * 4 if (t % 0.8) < 0.45 else 0
            f.alpha_composite(ph.rotate(8, Image.Resampling.BICUBIC, expand=True), (int(W / 2 - 150 + jx), int(H * 0.42 - 250)))
        return f
    raise ValueError(f"unknown noir shot {sh}")
