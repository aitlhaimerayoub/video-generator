"""Screen-space graphics: text sprites, labels, cards, charts, subtitles, vignette."""

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import style as S
from ..util import short_number


def text_size(txt, fnt):
    b = fnt.getbbox(txt, **S.text_kwargs(txt))
    return b[2] - b[0], b[3] - b[1], b


@lru_cache(maxsize=512)
def text_sprite(txt, font_name, size, color=S.TEXT, stroke=0, shadow=True, tracking=0, stroke_fill=None):
    """Pre-rendered RGBA text with soft drop shadow (cached)."""
    fnt = S.font(font_name, size)
    w, h, b = text_size(txt, fnt)
    if tracking:
        w += tracking * (len(txt) - 1)
    pad = int(size * 0.5) + stroke
    img = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("L", img.size, 0)
        sd = ImageDraw.Draw(sh)
        _draw_text(sd, (pad - b[0] + 2, pad - b[1] + 3), txt, fnt, 200, tracking, stroke)
        sh = sh.filter(ImageFilter.GaussianBlur(max(2, size * 0.12)))
        img.paste(Image.new("RGBA", img.size, (0, 0, 0, 255)), (0, 0), sh)
    d = ImageDraw.Draw(img)
    _draw_text(
        d,
        (pad - b[0], pad - b[1]),
        txt,
        fnt,
        S.rgba(color),
        tracking,
        stroke,
        stroke_fill=S.rgba(stroke_fill) if stroke_fill else (5, 10, 20, 230),
    )
    return img


def _draw_text(d, xy, txt, fnt, fill, tracking, stroke, stroke_fill=None):
    if not tracking or S.has_arabic(txt):  # Arabic letters must stay joined: never letter-space
        d.text(xy, txt, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill if stroke else None, **S.text_kwargs(txt))
        return
    x, y = xy
    for ch in txt:
        d.text((x, y), ch, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill if stroke else None)
        x += fnt.getlength(ch) + tracking


def paste(frame, spr, x, y, opacity=1.0, anchor="mm", scale=1.0):
    if opacity <= 0.01:
        return
    if scale != 1.0:
        spr = spr.resize((max(1, int(spr.width * scale)), max(1, int(spr.height * scale))), Image.Resampling.BILINEAR)
    w, h = spr.size
    ox = {"l": 0, "m": w / 2, "r": w}[anchor[0]]
    oy = {"t": 0, "m": h / 2, "b": h}[anchor[1]]
    px, py = int(round(x - ox)), int(round(y - oy))
    if opacity < 0.999:
        spr = spr.copy()
        spr.putalpha(spr.getchannel("A").point(lambda v: int(v * opacity)))
    W, H = frame.size
    if px >= W or py >= H or px + w <= 0 or py + h <= 0:
        return
    sx, sy = max(0, -px), max(0, -py)
    frame.alpha_composite(spr, (max(px, 0), max(py, 0)), (sx, sy))


def rounded_box(w, h, r, fill, outline=None, width=0, ss=2):
    img = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), r * ss, fill=fill, outline=outline, width=width * ss)
    return img.reduce(ss)


@lru_cache(maxsize=64)
def dot_sprite(radius, color, ring=True):
    ss = 4
    R = radius * 4
    n = int(R * 2 + 8) * ss
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = n / 2
    if ring:
        d.ellipse((c - R * ss, c - R * ss, c + R * ss, c + R * ss), fill=S.rgba(color, 40))
        d.ellipse((c - radius * 2 * ss, c - radius * 2 * ss, c + radius * 2 * ss, c + radius * 2 * ss), fill=S.rgba(color, 70))
    d.ellipse(
        (c - radius * ss, c - radius * ss, c + radius * ss, c + radius * ss),
        fill=S.rgba(color, 255),
        outline=(255, 255, 255, 255),
        width=max(1, int(radius * 0.35 * ss)),
    )
    return img.reduce(ss)


@lru_cache(maxsize=16)
def star_sprite(radius, color):
    ss = 4
    n = int(radius * 6) * ss
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = n / 2
    d.ellipse((c - radius * 2.6 * ss, c - radius * 2.6 * ss, c + radius * 2.6 * ss, c + radius * 2.6 * ss), fill=S.rgba(color, 55))
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = radius * ss * (1.5 if i % 2 == 0 else 0.62)
        pts.append((c + r * math.cos(a), c + r * math.sin(a)))
    d.polygon(pts, fill=S.rgba(color), outline=(255, 255, 255, 255))
    return img.reduce(ss)


@lru_cache(maxsize=4)
def vignette(W, H, strength=0.55):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    nx, ny = (x - W / 2) / (W / 2), (y - H / 2) / (H / 2)
    r = np.sqrt(nx * nx * 0.85 + ny * ny)
    a = np.clip((r - 0.55) / 0.9, 0, 1) ** 1.6 * 255 * strength
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 3] = a.astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def wrap(txt, fnt, max_w):
    words, lines, cur = txt.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if fnt.getlength(t, **S.text_kwargs(t)) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


@lru_cache(maxsize=512)
def subtitle_sprite(txt, W, H, style="dark", hi=-1):
    if style == "cinema":
        return _subtitle_cinema(txt, W, H, hi)
    ar = S.has_arabic(txt)
    size = int(H * (0.040 if W >= H else 0.030) * (1.12 if ar else 1.0))
    fnt = S.font(S.FONT_AR_BODY if ar else S.FONT_LABEL, size)
    max_w = int(W * (0.72 if W >= H else 0.86))
    lines = wrap(txt, fnt, max_w)[:2]
    lh = int(size * (1.45 if ar else 1.28))
    kw = S.text_kwargs(txt)
    tw = int(max(fnt.getlength(l, **kw) for l in lines))
    padx, pady = int(size * 0.7), int(size * 0.38)
    bw, bh = tw + 2 * padx, lh * len(lines) + 2 * pady - int(size * 0.18)
    parchment = style == "parchment"
    img = rounded_box(
        bw,
        bh,
        int(size * 0.35),
        (246, 236, 210, 238) if parchment else (4, 8, 16, 165),
        outline=(78, 50, 30, 255) if parchment else None,
        width=2 if parchment else 0,
    )
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        lw = fnt.getlength(l, **kw)
        d.text(
            ((bw - lw) / 2, pady + i * lh - size * (0.30 if ar else 0.08)),
            l,
            font=fnt,
            fill=(70, 44, 26, 255) if parchment else (250, 250, 250, 255),
            **kw,
        )
    return img


HI_COLOR = (255, 205, 70, 255)


def _subtitle_cinema(txt, W, H, hi=-1):
    """Large modern subtitle for vertical shorts: bold white, thick dark outline, soft shadow band."""
    ar = S.has_arabic(txt)
    size = int((H * 0.034 if W < H else H * 0.054) * (1.1 if ar else 1.0))
    fnt = S.font(S.FONT_AR_TITLE if ar else S.FONT_HEAD, size)
    kw = S.text_kwargs(txt)
    lines = wrap(txt, fnt, int(W * 0.86))
    while len(lines) > 2 and size > 24:  # never drop words: shrink until it fits on two lines
        size = int(size * 0.92)
        fnt = S.font(S.FONT_AR_TITLE if ar else S.FONT_HEAD, size)
        lines = wrap(txt, fnt, int(W * 0.86))
    lh = int(size * (1.5 if ar else 1.22))
    sw = max(3, int(size * 0.09))
    tw = int(max(fnt.getlength(l, **kw) for l in lines))
    padx, pady = int(size * 0.55), int(size * 0.32)
    bw, bh = tw + 2 * padx, lh * len(lines) + 2 * pady
    img = rounded_box(bw, bh, int(size * 0.3), (0, 0, 0, 120))
    d = ImageDraw.Draw(img)
    widx = 0
    for i, l in enumerate(lines):
        lw = fnt.getlength(l, **kw)
        y = pady + i * lh - size * (0.32 if ar else 0.06)
        if hi < 0 or ar:
            d.text(((bw - lw) / 2, y), l, font=fnt, fill=(255, 255, 255, 255), stroke_width=sw, stroke_fill=(0, 0, 0, 255), **kw)
            widx += len(l.split())
            continue
        # karaoke style: the word being spoken is drawn in gold
        x = (bw - lw) / 2
        for w in l.split():
            d.text((x, y), w, font=fnt, fill=HI_COLOR if widx == hi else (255, 255, 255, 255), stroke_width=sw, stroke_fill=(0, 0, 0, 255))
            x += fnt.getlength(w + " ")
            widx += 1
    return img


def chunk_subtitles(text, t0, t1, W, H, max_chars=None):
    """Split a sentence into balanced on-screen chunks (<= 2 lines) and distribute timing by length."""
    import math as _m

    max_chars = max_chars or (84 if W >= H else 52)
    words = text.split()
    n = max(1, _m.ceil(len(text) / max_chars))
    target = len(text) / n
    chunks, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        length = len(" ".join(cur))
        remaining = len(words) - i - 1
        if remaining and len(chunks) < n - 1:
            nxt = len(" ".join(cur + [words[i + 1]]))
            if words[i + 1][:1].isdigit() or w in ("سنة", "نحو", "عام"):  # keep "سنة 1085م" together
                continue
            punct = w.endswith((",", ";", ":", "."))
            if (length >= target * (0.7 if punct else 1.0)) or nxt > max_chars:
                chunks.append(" ".join(cur))
                cur = []
    if cur:
        chunks.append(" ".join(cur))
    total = sum(len(c) for c in chunks) or 1
    out, t = [], t0
    for c in chunks:
        dt = (t1 - t0) * len(c) / total
        out.append((t, t + dt, c))
        t += dt
    return out


# ------------------------------------------------------------------ cards
def card(W, H, w, h):
    return rounded_box(int(w), int(h), int(H * 0.018), S.CARD_BG, outline=(255, 255, 255, 28), width=1)


def stat_card(W, H, label, value, t, decimals=0, accent=S.ACCENT):
    """Animated number card. t in [0,1] drives the count-up."""
    u = H / 1080
    w, h = int(430 * u), int(150 * u)
    img = card(W, H, w, h)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, int(18 * u), int(6 * u), h - int(18 * u)), int(3 * u), fill=S.rgba(accent))
    shown = value * (1 - (1 - min(1, t)) ** 3)
    num = short_number(shown) if value >= 10000 else (f"{shown:,.{decimals}f}")
    d.text((int(30 * u), int(22 * u)), num, font=S.font(S.FONT_TITLE, int(64 * u)), fill=S.rgba(S.TEXT))
    d.text((int(32 * u), int(102 * u)), label.upper(), font=S.font(S.FONT_LABEL, int(22 * u)), fill=S.rgba(S.TEXT_DIM))
    return img


def bar_chart(W, H, title, items, t, highlight_name=None):
    u = H / 1080
    n = len(items)
    w = int(min(W * 0.62, 1100 * u))
    row = int(64 * u)
    h = int(120 * u + n * row)
    img = card(W, H, w, h)
    d = ImageDraw.Draw(img)
    d.text((int(36 * u), int(28 * u)), title.upper(), font=S.font(S.FONT_HEAD, int(34 * u)), fill=S.rgba(S.TEXT))
    vmax = max(v for _, v in items) or 1
    lab_w = int(260 * u)
    bar_max = w - lab_w - int(170 * u)
    for i, (name, v) in enumerate(items):
        y = int(96 * u + i * row)
        k = min(1, max(0, t * 1.4 - i * 0.12))
        k = 1 - (1 - k) ** 3
        col = S.ACCENT if name == highlight_name else S.ACCENT2
        d.text((int(36 * u), y + int(10 * u)), name[:22], font=S.font(S.FONT_LABEL, int(26 * u)), fill=S.rgba(S.TEXT))
        bw = int(bar_max * v / vmax * k)
        if bw > 2:
            d.rounded_rectangle((lab_w, y + int(8 * u), lab_w + bw, y + int(44 * u)), int(6 * u), fill=S.rgba(col, 235))
        d.text(
            (lab_w + bw + int(14 * u), y + int(10 * u)), short_number(v * k), font=S.font(S.FONT_HEAD, int(26 * u)), fill=S.rgba(S.TEXT_DIM)
        )
    return img


def chapter_title(W, H, title, number=None):
    u = H / 1080
    big = S.font(S.FONT_TITLE, int(78 * u))
    small = S.font(S.FONT_LABEL, int(24 * u))
    tw = big.getlength(title.upper())
    w = int(tw + 120 * u)
    h = int(170 * u)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if number:
        d.text((int(4 * u), int(8 * u)), f"CHAPTER {number}", font=small, fill=S.rgba(S.ACCENT))
    d.text((0, int(40 * u)), title.upper(), font=big, fill=S.rgba(S.TEXT))
    d.rectangle((int(4 * u), int(146 * u), int(4 * u + 120 * u), int(152 * u)), fill=S.rgba(S.ACCENT))
    sh = img.getchannel("A").filter(ImageFilter.GaussianBlur(10 * u))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(Image.new("RGBA", img.size, (0, 0, 0, 200)), (0, 0), sh)
    out.alpha_composite(img)
    return out


def year_card(W, H, year):
    u = H / 1080
    f = S.font(S.FONT_TITLE, int(120 * u))
    w = int(f.getlength(year) + 80 * u)
    img = Image.new("RGBA", (w, int(170 * u)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((int(20 * u), 0), year, font=f, fill=S.rgba(S.ACCENT))
    sh = img.getchannel("A").filter(ImageFilter.GaussianBlur(14 * u))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(Image.new("RGBA", img.size, (0, 0, 0, 220)), (0, 0), sh)
    out.alpha_composite(img)
    return out


def callout(W, H, text, icon="▲"):
    u = H / 1080
    f = S.font(S.FONT_LABEL, int(30 * u))
    w = int(f.getlength(text) + 110 * u)
    h = int(70 * u)
    img = card(W, H, w, h)
    d = ImageDraw.Draw(img)
    d.polygon([(int(30 * u), int(48 * u)), (int(46 * u), int(20 * u)), (int(62 * u), int(48 * u))], fill=S.rgba(S.ACCENT))
    d.text((int(80 * u), int(17 * u)), text, font=f, fill=S.rgba(S.TEXT))
    return img


# ------------------------------------------------------------------ Arabic typography
def star8(d, cx, cy, r, fill, outline=None, width=1):
    """Eight-pointed star (khatam), a classic Maghrebi/Andalusi ornament."""
    pts = []
    for i in range(16):
        a = math.pi / 8 * i - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.62
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill, outline=outline, width=width)


def ornament_line(w, h, color, ss=3):
    img = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cy = h * ss / 2
    d.line([(0, cy), (w * ss * 0.42, cy)], fill=color, width=2 * ss)
    d.line([(w * ss * 0.58, cy), (w * ss, cy)], fill=color, width=2 * ss)
    star8(d, w * ss / 2, cy, h * ss * 0.45, color)
    star8(d, w * ss / 2, cy, h * ss * 0.2, (0, 0, 0, 0))
    for x in (w * ss * 0.44, w * ss * 0.56):
        d.ellipse((x - 3 * ss, cy - 3 * ss, x + 3 * ss, cy + 3 * ss), fill=color)
    return img.reduce(ss)


def ar_title(frame, c, t, a, k, W, H, u):
    """Big Arabic title with ornament + subtitle, revealed with a soft rise."""
    title = c["text"]
    sub = c.get("sub")
    fsz = int(c.get("size", 112) * u)
    spr = text_sprite(title, S.FONT_AR_TITLE, fsz, tuple(c.get("color", (246, 214, 150))))
    y = H * c.get("y", 0.42)
    paste(frame, spr, W / 2, y + (1 - k) * 24 * u, a)
    orn = ornament_line(int(560 * u), int(36 * u), S.rgba(S.ACCENT, 230))
    paste(frame, orn, W / 2, y + fsz * 0.78, a)
    if sub:
        a2 = a * max(0.0, min(1.0, (t - c.get("t_in", 0) - 0.6) / 0.8))
        s2 = text_sprite(sub, S.FONT_AR_BODY, int(c.get("sub_size", 46) * u), (236, 232, 222))
        paste(frame, s2, W / 2, y + fsz * 0.78 + 64 * u, a2)
    if c.get("kicker"):
        s3 = text_sprite(c["kicker"], S.FONT_AR_LIGHT, int(32 * u), S.ACCENT)
        paste(frame, s3, W / 2, y - fsz * 0.75, a)


def ar_chapter(W, H, text, number=None):
    u = H / 1080
    big = S.font(S.FONT_AR_TITLE, int(70 * u))
    small = S.font(S.FONT_AR_BODY, int(30 * u))
    kw = S.text_kwargs(text)
    tw = int(big.getlength(text, **kw))
    w = int(tw + 140 * u)
    h = int(190 * u)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if number:
        lab = f"الفصل {number}"
        lw = small.getlength(lab, direction="rtl", language="ar")
        d.text((w - lw - 6 * u, 0), lab, font=small, fill=S.rgba(S.ACCENT), direction="rtl", language="ar")
    d.text((w - tw - 4 * u, 40 * u), text, font=big, fill=S.rgba((246, 236, 214)), **kw)
    orn = ornament_line(int(200 * u), int(26 * u), S.rgba(S.ACCENT, 255))
    img.alpha_composite(orn, (int(w - orn.width), int(h - orn.height - 4 * u)))
    sh = img.getchannel("A").filter(ImageFilter.GaussianBlur(10 * u))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(Image.new("RGBA", img.size, (0, 0, 0, 210)), (0, 0), sh)
    out.alpha_composite(img)
    return out


def date_card(W, H, text, sub=None):
    u = H / 1080
    f = S.font(S.FONT_AR_TITLE, int(96 * u))
    fs = S.font(S.FONT_AR_BODY, int(36 * u))
    kw = S.text_kwargs(text)
    w = int(max(f.getlength(text, **kw), fs.getlength(sub or "", **S.text_kwargs(sub or "")) if sub else 0) + 80 * u)
    h = int(215 * u if sub else 150 * u)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((int(20 * u), 0), text, font=f, fill=S.rgba(S.ACCENT), **kw)
    if sub:
        d.text((int(22 * u), int(138 * u)), sub, font=fs, fill=(236, 230, 214, 255), **S.text_kwargs(sub))
    sh = img.getchannel("A").filter(ImageFilter.GaussianBlur(14 * u))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(Image.new("RGBA", img.size, (0, 0, 0, 230)), (0, 0), sh)
    out.alpha_composite(img)
    return out


@lru_cache(maxsize=64)
def unit_sprite(label, color, u, wscale=1.0):
    """Schematic army block (map symbol) with an Arabic/Latin label above it."""
    ss = 3
    bw, bh = int(150 * u * wscale), int(46 * u)
    fnt = S.font(S.FONT_AR_BODY if S.has_arabic(label) else S.FONT_LABEL, int(28 * u))
    kw = S.text_kwargs(label)
    lw = int(fnt.getlength(label, **kw)) + int(24 * u)
    W = max(bw, lw) + int(20 * u)
    Hh = bh + int(56 * u)
    img = Image.new("RGBA", (W * ss, Hh * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0 = (W - bw) / 2 * ss
    y0 = (Hh - bh - 4 * u) * ss
    d.rounded_rectangle(
        (x0, y0, x0 + bw * ss, y0 + bh * ss), int(8 * u * ss), fill=color + (215,), outline=(255, 255, 255, 230), width=int(2 * u * ss)
    )
    # crossed-lines cavalry/infantry style mark
    d.line(
        [(x0 + 10 * u * ss, y0 + 8 * u * ss), (x0 + bw * ss - 10 * u * ss, y0 + bh * ss - 8 * u * ss)],
        fill=(255, 255, 255, 200),
        width=int(2 * u * ss),
    )
    d.line(
        [(x0 + 10 * u * ss, y0 + bh * ss - 8 * u * ss), (x0 + bw * ss - 10 * u * ss, y0 + 8 * u * ss)],
        fill=(255, 255, 255, 200),
        width=int(2 * u * ss),
    )
    small = img.reduce(ss)
    dd = ImageDraw.Draw(small)
    tw = fnt.getlength(label, **kw)
    dd.rounded_rectangle(((W - tw) / 2 - 10 * u, 0, (W + tw) / 2 + 10 * u, 44 * u), int(6 * u), fill=(6, 10, 18, 200))
    dd.text(((W - tw) / 2, -4 * u if S.has_arabic(label) else 6 * u), label, font=fnt, fill=(250, 246, 236, 255), **kw)
    return small
