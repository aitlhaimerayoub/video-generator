"""Motion-graphics component library (original designs, no third-party branding).

Each component draws one animated layer for time t (seconds since the scene start). They are used as noir
"mg_*" shots, so they get the shared camera, colour grade, grain, intro transitions and subtitles.

Components:
    KineticTitle        mg_kinetic     words fly / snap in, one emphasised word
    AnimatedCounter     mg_counter     a number from the narration counts up, with its label and an icon
    TimelineReveal      mg_timeline    the years of the story on an animated line, current one highlighted
    DataChartReveal     mg_chart       bars grow for 2-4 values taken from the same sentence
    AnimatedCallout     mg_callout     photo + drawn circle + arrow + label
    ImageParallax       mg_parallax    photo split into depth layers moving at different speeds
    SplitScreenCompare  mg_split       two photos side by side / stacked, wipe reveal, two labels
    ArchivalPaper       mg_archive     photo printed on aged paper with tape, editorial caption
    ParticleBackground  mg_particles   drifting particles + light rays behind a keyword
"""

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageOps

from . import style as S
from ..util import ease_in_out_cubic, ease_out_cubic, lerp

THEMES = {  # background top, bottom, accent, secondary accent
    "mystery": ((12, 16, 32), (2, 3, 8), (120, 200, 255), (255, 90, 90)),
    "history": ((44, 30, 18), (10, 7, 4), (246, 186, 72), (210, 120, 70)),
    "science": ((6, 22, 44), (1, 4, 12), (72, 220, 230), (160, 120, 255)),
    "geography": ((8, 34, 46), (2, 10, 16), (120, 220, 150), (246, 186, 72)),
    "documentary": ((24, 24, 30), (6, 6, 9), (246, 186, 72), (120, 200, 255)),
    "storytelling": ((30, 12, 24), (6, 2, 6), (255, 110, 90), (255, 200, 120)),
}


def theme(name):
    return THEMES.get(name, THEMES["documentary"])


def _ease_back(x, s=1.6):
    x = max(0.0, min(1.0, x)) - 1
    return x * x * ((s + 1) * x + s) + 1


@lru_cache(maxsize=16)
def _bg(W, H, name):
    top, bot, acc, _ = theme(name)
    a = np.linspace(0, 1, H)[:, None, None]
    arr = np.array(top, float) * (1 - a) + np.array(bot, float) * a
    img = Image.fromarray(np.repeat(arr, W, axis=1).astype(np.uint8), "RGB").convert("RGBA")
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    d.ellipse((W * 0.1, H * 0.15, W * 0.9, H * 0.65), fill=acc + (40,))
    img.alpha_composite(g.filter(ImageFilter.GaussianBlur(W // 5)))
    # faint editorial grid
    d = ImageDraw.Draw(img)
    step = W // 12
    for x in range(0, W, step):
        d.line([(x, 0), (x, H)], fill=(255, 255, 255, 8))
    for y in range(0, H, step):
        d.line([(0, y), (W, y)], fill=(255, 255, 255, 8))
    return img


def _font(size, arabic=False, weight="title"):
    if arabic:
        return S.font(S.FONT_AR_TITLE if weight == "title" else S.FONT_AR_BODY, size)
    return S.font({"title": S.FONT_TITLE, "head": S.FONT_HEAD, "semi": S.FONT_SEMI, "label": S.FONT_LABEL}.get(weight, S.FONT_TITLE), size)


def _text(d, xy, txt, size, color, anchor="mm", weight="title", stroke=0, stroke_fill=(0, 0, 0)):
    ar = S.has_arabic(txt)
    f = _font(size, ar, weight)
    d.text(
        xy, txt, font=f, fill=color, anchor=anchor if not ar else anchor, stroke_width=stroke, stroke_fill=stroke_fill, **S.text_kwargs(txt)
    )
    return f


def _fit_size(txt, max_w, size, weight="title"):
    ar = S.has_arabic(txt)
    while size > 20:
        f = _font(size, ar, weight)
        if f.getlength(txt, **S.text_kwargs(txt)) <= max_w:
            return size
        size = int(size * 0.9)
    return size


def _alpha(img, a):
    if a >= 0.999:
        return img
    img = img.copy()
    img.putalpha(img.getchannel("A").point(lambda v: int(v * max(0.0, a))))
    return img


# ------------------------------------------------------------------ icons (simple vector, original)
def icon(name, size, color):
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = color + (255,)
    w = max(3, s // 14)
    if name == "pin":
        d.ellipse((s * 0.25, s * 0.08, s * 0.75, s * 0.58), outline=c, width=w)
        d.polygon([(s * 0.3, s * 0.45), (s * 0.7, s * 0.45), (s * 0.5, s * 0.92)], fill=c)
        d.ellipse((s * 0.4, s * 0.22, s * 0.6, s * 0.42), fill=c)
    elif name == "calendar":
        d.rounded_rectangle((s * 0.12, s * 0.2, s * 0.88, s * 0.88), s // 10, outline=c, width=w)
        d.rectangle((s * 0.12, s * 0.2, s * 0.88, s * 0.38), fill=c)
        for i in range(3):
            for j in range(2):
                d.rectangle((s * (0.24 + i * 0.22), s * (0.48 + j * 0.18), s * (0.34 + i * 0.22), s * (0.58 + j * 0.18)), fill=c)
    elif name == "people":
        for k, x in enumerate((0.32, 0.68)):
            d.ellipse((s * (x - 0.12), s * 0.18, s * (x + 0.12), s * 0.42), fill=c)
            d.pieslice((s * (x - 0.22), s * 0.46, s * (x + 0.22), s * 1.0), 180, 360, fill=c)
    elif name == "ruler":
        d.rounded_rectangle((s * 0.06, s * 0.36, s * 0.94, s * 0.64), s // 14, outline=c, width=w)
        for i in range(1, 8):
            x = s * (0.06 + i * 0.11)
            d.line([(x, s * 0.36), (x, s * (0.5 if i % 2 else 0.56))], fill=c, width=max(2, w // 2))
    elif name == "ship":
        d.polygon([(s * 0.1, s * 0.58), (s * 0.9, s * 0.58), (s * 0.74, s * 0.8), (s * 0.26, s * 0.8)], fill=c)
        d.line([(s * 0.5, s * 0.15), (s * 0.5, s * 0.58)], fill=c, width=w)
        d.polygon([(s * 0.52, s * 0.18), (s * 0.78, s * 0.52), (s * 0.52, s * 0.52)], fill=c)
    elif name == "plane":
        d.polygon(
            [
                (s * 0.5, s * 0.06),
                (s * 0.58, s * 0.4),
                (s * 0.94, s * 0.58),
                (s * 0.58, s * 0.56),
                (s * 0.56, s * 0.82),
                (s * 0.68, s * 0.92),
                (s * 0.32, s * 0.92),
                (s * 0.44, s * 0.82),
                (s * 0.42, s * 0.56),
                (s * 0.06, s * 0.58),
                (s * 0.42, s * 0.4),
            ],
            fill=c,
        )
    elif name == "money":
        d.ellipse((s * 0.12, s * 0.12, s * 0.88, s * 0.88), outline=c, width=w)
        _text(d, (s / 2, s / 2), "$", int(s * 0.5), c)
    elif name == "atom":
        for ang in (0, 60, 120):
            el = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            ImageDraw.Draw(el).ellipse((s * 0.08, s * 0.36, s * 0.92, s * 0.64), outline=c, width=max(2, w // 2))
            img.alpha_composite(el.rotate(ang, Image.Resampling.BICUBIC))
        d.ellipse((s * 0.42, s * 0.42, s * 0.58, s * 0.58), fill=c)
    elif name == "mountain":
        d.polygon([(s * 0.05, s * 0.85), (s * 0.38, s * 0.25), (s * 0.55, s * 0.55), (s * 0.68, s * 0.38), (s * 0.95, s * 0.85)], fill=c)
    elif name == "wave":
        for k in range(3):
            pts = [(x, s * (0.35 + k * 0.18) + math.sin(x / s * 6.28 * 1.5) * s * 0.06) for x in np.linspace(s * 0.05, s * 0.95, 30)]
            d.line(pts, fill=c, width=w)
    else:  # "spark" default
        for k in range(8):
            a = k * math.pi / 4
            r0, r1 = s * 0.12, s * (0.46 if k % 2 == 0 else 0.3)
            d.line(
                [(s / 2 + math.cos(a) * r0, s / 2 + math.sin(a) * r0), (s / 2 + math.cos(a) * r1, s / 2 + math.sin(a) * r1)],
                fill=c,
                width=w,
            )
    return img


ICON_WORDS = {
    "pin": "city ville مدينة place lieu located situé border frontière حدود region région",
    "calendar": "year years ans année century siècle عام سنة قرن",
    "people": "people population inhabitants habitants personnes peuple سكان شخص الناس",
    "ruler": "km kilometres kilometers miles metres meters mètres long longue length طول كيلومتر متر",
    "ship": "ship ships navire bateau sea mer ocean océan سفينة سفن بحر محيط",
    "plane": "plane planes aircraft avion avions flight vol طائرة طائرات رحلة",
    "money": "dollar dollars euro euros $ € million billion milliard دولار مليار",
    "atom": "atom science energy énergie physique particle طاقة ذرة",
    "mountain": "mountain montagne peak sommet altitude جبل قمة",
    "wave": "river fleuve rivière water eau flood crue نهر ماء فيضان",
}


def pick_icon(text):
    t = text.lower()
    best, score = "spark", 0
    for name, words in ICON_WORDS.items():
        sc = sum(1 for w in words.split() if w in t)
        if sc > score:
            best, score = name, sc
    return best


# ------------------------------------------------------------------ components
def kinetic(P, W, H, t):
    th = P.get("theme", "documentary")
    f = _bg(W, H, th).copy()
    words = P["text"].split()
    emph = P.get("emphasis", "")
    acc = theme(th)[2]
    ar = S.has_arabic(P["text"])
    maxw = W * 0.84
    size = int(W * (0.11 if H > W else 0.07))
    while True:
        lines, cur = [], []
        for w in words:  # greedy wrap at the title size
            test = " ".join(cur + [w])
            if cur and _font(size, ar).getlength(test, **S.text_kwargs(test)) > maxw:
                lines.append(cur)
                cur = [w]
            else:
                cur.append(w)
        if cur:
            lines.append(cur)
        if len(lines) <= 4 or size <= 40:
            break
        size = int(size * 0.88)
    lh = size * (1.45 if ar else 1.15)
    y0 = H * P.get("y", 0.42) - lh * len(lines) / 2
    idx = 0
    for li, ln in enumerate(lines):
        line_txt = " ".join(ln)
        fnt = _font(size, ar)
        total = fnt.getlength(line_txt, **S.text_kwargs(line_txt))
        if ar:  # RTL: animate whole line (word geometry is reversed)
            k = _ease_back((t - 0.1 - li * 0.18) / 0.45)
            if k > 0:
                lay = Image.new("RGBA", (W, int(lh * 1.4)), (0, 0, 0, 0))
                _text(ImageDraw.Draw(lay), (W / 2, lh * 0.6), line_txt, size, (255, 255, 255, 255), stroke=3)
                lay = _alpha(lay, min(1, k))
                f.alpha_composite(lay, (0, int(y0 + li * lh - lh * 0.1 + (1 - min(1, k)) * 40)))
            idx += len(ln)
            continue
        x = W / 2 - total / 2
        for w in ln:
            delay = 0.08 + idx * 0.07
            k = (t - delay) / 0.35
            if k > 0:
                kk = _ease_back(k)
                is_emph = emph and emph.lower().strip(".,;:!?") in w.lower()
                col = acc if is_emph else (255, 255, 255)
                ww = fnt.getlength(w)
                lay = Image.new("RGBA", (int(ww + 40), int(lh * 1.3)), (0, 0, 0, 0))
                ImageDraw.Draw(lay).text((20, lh * 0.1), w, font=fnt, fill=col + (255,), stroke_width=3, stroke_fill=(0, 0, 0, 255))
                if is_emph:
                    bar = ImageDraw.Draw(lay)
                    bar.rectangle((20, lh * 0.95, 20 + ww * min(1, max(0, (t - delay - 0.2) / 0.4)), lh * 1.02), fill=col + (255,))
                yoff = (1 - min(1, kk)) * 60
                f.alpha_composite(_alpha(lay, min(1, k * 1.5)), (int(x - 20), int(y0 + li * lh + yoff)))
            x += fnt.getlength(w + " ")
            idx += 1
    return f


def counter(P, W, H, t):
    th = P.get("theme", "documentary")
    f = _bg(W, H, th).copy()
    acc = theme(th)[2]
    d = ImageDraw.Draw(f)
    val, dec = P["value"], P.get("decimals", 0)
    k = ease_out_cubic(min(1.0, max(0.0, (t - 0.2) / P.get("count_time", 1.6))))
    cur = val * k
    num = f"{cur:,.{dec}f}".replace(",", " " if P.get("lang") == "fr" else ",")
    txt = f"{P.get('prefix', '')}{num}{P.get('suffix', '')}"
    size = _fit_size(f"{P.get('prefix', '')}{val:,.{dec}f}{P.get('suffix', '')}", W * 0.86, int(W * (0.2 if H > W else 0.13)))
    cy = H * 0.40
    # ring that fills with the count
    R = W * (0.34 if H > W else 0.2)
    d.arc((W / 2 - R, cy - R, W / 2 + R, cy + R), 0, 360, fill=(255, 255, 255, 30), width=int(W * 0.012))
    d.arc((W / 2 - R, cy - R, W / 2 + R, cy + R), -90, -90 + 360 * k, fill=acc + (255,), width=int(W * 0.012))
    ic = icon(P.get("icon", "spark"), int(W * 0.16), acc)
    pop = _ease_back((t - 0.05) / 0.4)
    if pop > 0:
        ic2 = ic.resize((max(1, int(ic.width * pop)), max(1, int(ic.height * pop))))
        f.alpha_composite(ic2, (int(W / 2 - ic2.width / 2), int(cy - R * 0.62 - ic2.height / 2)))
    _text(d, (W / 2, cy + size * 0.05), txt, size, (255, 255, 255, 255), stroke=4)
    lab = P.get("label", "")
    if lab:
        a = min(1.0, max(0.0, (t - 0.9) / 0.4))
        ls = _fit_size(lab, W * 0.8, int(W * (0.05 if H > W else 0.032)), "semi")
        lay = Image.new("RGBA", (W, int(ls * 2.2)), (0, 0, 0, 0))
        _text(ImageDraw.Draw(lay), (W / 2, ls), lab, ls, acc + (255,), weight="semi")
        f.alpha_composite(_alpha(lay, a), (0, int(cy + R * 0.55 + (1 - a) * 20)))
    return f


def timeline(P, W, H, t):
    th = P.get("theme", "history")
    f = _bg(W, H, th).copy()
    acc, acc2 = theme(th)[2], theme(th)[3]
    d = ImageDraw.Draw(f)
    years = P["years"]
    cur = P.get("current")
    vertical = H > W
    n = len(years)
    k = ease_in_out_cubic(min(1.0, t / 1.2))
    if vertical:
        x = W * 0.3
        y0, y1 = H * 0.16, H * 0.64
        d.line([(x, y0), (x, lerp(y0, y1, k))], fill=(255, 255, 255, 120), width=6)
        for i, y in enumerate(years):
            yy = lerp(y0, y1, i / max(1, n - 1)) if n > 1 else (y0 + y1) / 2
            appear = (t - 0.2 - i * 0.18) / 0.3
            if appear <= 0:
                continue
            on = y == cur
            r = (30 if on else 16) * min(1, _ease_back(appear))
            d.ellipse((x - r, yy - r, x + r, yy + r), fill=(acc if on else (200, 200, 210)) + (255,))
            if on:
                pr = r + 10 + 8 * math.sin(t * 5)
                d.ellipse((x - pr, yy - pr, x + pr, yy + pr), outline=acc + (160,), width=4)
            _text(d, (x + 60, yy), str(y), 96 if on else 56, (acc if on else (230, 230, 235)) + (255,), anchor="lm", stroke=2)
    else:
        y = H * 0.48
        x0, x1 = W * 0.1, W * 0.9
        d.line([(x0, y), (lerp(x0, x1, k), y)], fill=(255, 255, 255, 120), width=6)
        for i, yr in enumerate(years):
            xx = lerp(x0, x1, i / max(1, n - 1)) if n > 1 else W / 2
            appear = (t - 0.2 - i * 0.18) / 0.3
            if appear <= 0:
                continue
            on = yr == cur
            r = (26 if on else 14) * min(1, _ease_back(appear))
            d.ellipse((xx - r, y - r, xx + r, y + r), fill=(acc if on else (200, 200, 210)) + (255,))
            _text(d, (xx, y - 70 if i % 2 == 0 else y + 70), str(yr), 72 if on else 44, (acc if on else (230, 230, 235)) + (255,), stroke=2)
    if P.get("caption"):
        a = min(1.0, max(0.0, (t - 0.8) / 0.4))
        lay = Image.new("RGBA", (W, 160), (0, 0, 0, 0))
        cs = _fit_size(P["caption"], W * 0.8, 54, "semi")
        _text(ImageDraw.Draw(lay), (W / 2, 80), P["caption"], cs, acc2 + (255,), weight="semi")
        f.alpha_composite(_alpha(lay, a), (0, int(H * (0.68 if vertical else 0.72))))
    return f


def chart(P, W, H, t):
    th = P.get("theme", "documentary")
    f = _bg(W, H, th).copy()
    acc, acc2 = theme(th)[2], theme(th)[3]
    d = ImageDraw.Draw(f)
    vals = P["values"]  # [(label, value)]
    vmax = max(v for _, v in vals) or 1
    n = len(vals)
    vertical = H > W
    area = (W * 0.12, H * 0.18, W * 0.88, H * (0.62 if vertical else 0.78))
    bw = (area[2] - area[0]) / n * 0.62
    d.line([(area[0], area[3]), (area[2], area[3])], fill=(255, 255, 255, 160), width=4)
    for i, (lab, v) in enumerate(vals):
        k = ease_out_cubic(min(1.0, max(0.0, (t - 0.2 - i * 0.15) / 0.9)))
        cx = area[0] + (i + 0.5) * (area[2] - area[0]) / n
        h = (area[3] - area[1]) * 0.88 * (v / vmax) * k
        col = acc if i == n - 1 else acc2
        d.rounded_rectangle((cx - bw / 2, area[3] - h, cx + bw / 2, area[3]), 12, fill=col + (235,))
        if k > 0.05:
            _text(d, (cx, area[3] - h - 40), P.get("fmt", "{:,.0f}").format(v * k), 56 if vertical else 44, (255, 255, 255, 255), stroke=2)
        ls = _fit_size(lab, bw * 1.5, 40, "semi")
        _text(d, (cx, area[3] + 42), lab, ls, (230, 230, 235, 255), weight="semi")
    if P.get("title"):
        _text(d, (W / 2, area[1] - 40), P["title"], _fit_size(P["title"], W * 0.86, 54, "head"), acc + (255,), weight="head")
    return f


@lru_cache(maxsize=12)
def _photo(path, w, h):
    im = Image.open(path).convert("RGB")
    return ImageOps.fit(im, (int(w), int(h)), Image.Resampling.LANCZOS).convert("RGBA")


def callout(P, W, H, t, dur):
    from .noir import photo_graded

    can, _ = photo_graded(P["image"], W, H, P.get("grade", "neutral"), 1.0)
    k = min(1.0, t / max(0.1, dur))
    z = 1.04 + 0.12 * k
    vw, vh = can.width / (z * 1.22), can.height / (z * 1.22)
    cx, cy = can.width * P.get("fx", 0.5), can.height * P.get("fy", 0.45)
    x0 = min(max(0, cx - vw / 2), can.width - vw)
    y0 = min(max(0, cy - vh / 2), can.height - vh)
    f = can.resize((W, H), Image.Resampling.BILINEAR, box=(x0, y0, x0 + vw, y0 + vh))
    acc = theme(P.get("theme", "documentary"))[2]
    d = ImageDraw.Draw(f)
    tx, ty = W * P.get("tx", 0.55), H * P.get("ty", 0.42)
    R = W * 0.16
    a = ease_in_out_cubic(min(1.0, max(0.0, (t - 0.4) / 0.8)))
    if a > 0:
        d.arc((tx - R, ty - R * 0.8, tx + R, ty + R * 0.8), -100, -100 + 350 * a, fill=acc + (255,), width=int(W * 0.009))
    b = ease_out_cubic(min(1.0, max(0.0, (t - 1.0) / 0.5)))
    if b > 0:
        sx, sy = W * 0.2, H * 0.2
        ex, ey = lerp(sx, tx - R * 0.8, b), lerp(sy, ty - R * 0.6, b)
        d.line([(sx, sy), (ex, ey)], fill=acc + (255,), width=int(W * 0.008))
        ang = math.atan2(ey - sy, ex - sx)
        L = W * 0.035
        d.polygon(
            [
                (ex, ey),
                (ex - L * math.cos(ang - 0.4), ey - L * math.sin(ang - 0.4)),
                (ex - L * math.cos(ang + 0.4), ey - L * math.sin(ang + 0.4)),
            ],
            fill=acc + (255,),
        )
        lab = P.get("label", "")
        if lab:
            ls = _fit_size(lab, W * 0.6, int(W * 0.05), "head")
            fnt = _font(ls, S.has_arabic(lab), "head")
            lw = fnt.getlength(lab, **S.text_kwargs(lab))
            bx, by = max(20, sx - lw / 2), sy - ls * 1.9
            box = Image.new("RGBA", (int(lw + 40), int(ls * 1.6)), acc + (235,))
            ImageDraw.Draw(box).text((20, ls * 0.12), lab, font=fnt, fill=(10, 10, 14, 255), **S.text_kwargs(lab))
            f.alpha_composite(_alpha(box, b), (int(min(bx, W - box.width - 20)), int(by)))
    return f


def parallax(P, W, H, t, dur):
    """Fake depth: background = blurred, slower; midground = sharp centre crop with soft edge, faster."""
    from .noir import photo_graded

    can, _ = photo_graded(P["image"], W, H, P.get("grade", "neutral"), 1.0)
    k = min(1.0, t / max(0.1, dur))
    d = P.get("dir", 1)
    bg = _par_bg(P["image"], W, H, P.get("grade", "neutral"))
    off = (k - 0.5) * W * 0.04 * d
    f = bg.resize((W, H), Image.Resampling.BILINEAR, box=(W * 0.05 + off, H * 0.05, W * 1.05 + off, H * 1.05))
    fw, fh = W * 0.86, H * (0.58 if H > W else 0.74)
    z = 1.0 + 0.10 * k
    vw, vh = can.width / (1.22 * z) * (fw / W), can.height / (1.22 * z) * (fh / H)
    cx = can.width * (0.5 - 0.04 * d + 0.08 * d * k)
    cy = can.height * 0.5
    mid = can.resize((int(fw), int(fh)), Image.Resampling.BILINEAR, box=(cx - vw / 2, cy - vh / 2, cx + vw / 2, cy + vh / 2))
    mask = _soft_mask(int(fw), int(fh))
    mid.putalpha(mask)
    sh = Image.new("RGBA", (int(fw) + 80, int(fh) + 80), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((40, 50, fw + 40, fh + 50), 30, fill=(0, 0, 0, 150))
    f.alpha_composite(sh.filter(ImageFilter.GaussianBlur(24)), (int(W / 2 - fw / 2 - 40 + off * 3), int(H * 0.42 - fh / 2 - 40)))
    f.alpha_composite(mid, (int(W / 2 - fw / 2 + off * 3), int(H * 0.42 - fh / 2)))
    return f


@lru_cache(maxsize=8)
def _par_bg(path, W, H, grade):
    from .noir import photo_graded

    can, _ = photo_graded(path, W, H, grade, 1.0)
    return ImageEnhance.Brightness(can.filter(ImageFilter.GaussianBlur(22))).enhance(0.45)


@lru_cache(maxsize=8)
def _soft_mask(w, h):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 28, fill=255)
    return m


def split(P, W, H, t, dur):
    th = P.get("theme", "documentary")
    f = _bg(W, H, th).copy()
    acc = theme(th)[2]
    vertical = H > W
    k = ease_in_out_cubic(min(1.0, t / 0.8))
    labels = P.get("labels", ["", ""])
    for i, path in enumerate(P["images"][:2]):
        if vertical:
            box = (0, int(H * (0.08 + i * 0.32)), W, int(H * (0.38 + i * 0.32)))
        else:
            box = (int(W * (0.02 + i * 0.49)), int(H * 0.12), int(W * (0.49 + i * 0.49)), int(H * 0.82))
        bw, bh = box[2] - box[0], box[3] - box[1]
        im = _photo(path, bw * 1.1, bh * 1.1)
        dz = 0.05 * min(1.0, t / max(0.1, dur))
        im = im.resize((bw, bh), Image.Resampling.BILINEAR, box=(im.width * dz, im.height * dz, im.width * (1 - dz), im.height * (1 - dz)))
        reveal = max(0.0, min(1.0, k * 1.4 - i * 0.4))
        if reveal <= 0:
            continue
        if vertical:
            im = im.crop((0, 0, int(bw * reveal) or 1, bh))
        else:
            im = im.crop((0, 0, bw, int(bh * reveal) or 1))
        f.alpha_composite(im, box[:2])
        if labels[i] and reveal >= 1:
            ls = _fit_size(labels[i], bw * 0.8, 46, "head")
            lay = Image.new("RGBA", (bw, int(ls * 1.8)), (0, 0, 0, 150))
            _text(ImageDraw.Draw(lay), (bw / 2, ls * 0.9), labels[i], ls, (255, 255, 255, 255), weight="head")
            f.alpha_composite(lay, (box[0], box[3] - lay.height))
    d = ImageDraw.Draw(f)
    if vertical:
        d.rectangle((0, H * 0.38 - 4, W * k, H * 0.38 + 4), fill=acc + (255,))
    else:
        d.rectangle((W / 2 - 4, H * 0.12, W / 2 + 4, H * 0.12 + H * 0.7 * k), fill=acc + (255,))
    vs = int(W * (0.09 if vertical else 0.05))
    if k >= 1:
        cxy = (W / 2, H * 0.38) if vertical else (W / 2, H * 0.47)
        d.ellipse((cxy[0] - vs, cxy[1] - vs, cxy[0] + vs, cxy[1] + vs), fill=acc + (255,))
        _text(d, cxy, P.get("vs", "VS"), int(vs * 0.8), (10, 10, 14, 255))
    return f


@lru_cache(maxsize=2)
def _paper(W, H):
    rng = np.random.default_rng(4)
    base = np.array([226, 212, 180], float)
    n = rng.normal(0, 10, (H // 4, W // 4))
    arr = np.clip(base[None, None, :] + n[..., None], 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").resize((W, H), Image.Resampling.BICUBIC).convert("RGBA")
    y, x = np.mgrid[0:H, 0:W]
    v = (np.sqrt(((x - W / 2) / W) ** 2 + ((y - H / 2) / H) ** 2) * 1.6).clip(0, 1)
    burn = Image.fromarray((v**2.2 * 170).astype(np.uint8), "L")
    img.alpha_composite(Image.merge("RGBA", (Image.new("L", (W, H), 90), Image.new("L", (W, H), 60), Image.new("L", (W, H), 30), burn)))
    return img


def archive(P, W, H, t, dur):
    """Archival treatment: the photo printed in black & white on aged paper, with tape and a caption."""
    f = _paper(W, H).copy()
    vertical = H > W
    pw, ph = W * 0.8, H * (0.46 if vertical else 0.62)
    im = _photo(P["image"], pw, ph)
    im = ImageOps.grayscale(im.convert("RGB"))
    im = ImageOps.colorize(im, (40, 30, 22), (238, 226, 200)).convert("RGBA")
    k = min(1.0, t / max(0.1, dur))
    drop = _ease_back(min(1.0, t / 0.55))
    rot = P.get("rot", -2.5) * (1 - 0.3 * k)
    frame = Image.new("RGBA", (int(pw + 40), int(ph + 40)), (250, 246, 236, 255))
    frame.alpha_composite(im, (20, 20))
    tape = Image.new("RGBA", (int(pw * 0.25), 46), (240, 230, 190, 170))
    frame.alpha_composite(tape, (int(pw * 0.1), 0))
    frame.alpha_composite(tape, (int(pw * 0.65), 0))
    fr = frame.rotate(rot, Image.Resampling.BICUBIC, expand=True)
    sc = 1.15 - 0.15 * drop + 0.04 * k
    fr = fr.resize((max(1, int(fr.width * sc)), max(1, int(fr.height * sc))), Image.Resampling.BILINEAR)
    sh = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    sh.putalpha(fr.getchannel("A").point(lambda v: int(v * 0.45)))
    y = H * (0.36 if vertical else 0.44) - fr.height / 2
    f.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)), (int(W / 2 - fr.width / 2 + 14), int(y + 20)))
    f.alpha_composite(_alpha(fr, min(1.0, t / 0.25)), (int(W / 2 - fr.width / 2), int(y)))
    if P.get("caption"):
        a = min(1.0, max(0.0, (t - 0.6) / 0.5))
        cs = _fit_size(P["caption"], W * 0.82, 52 if vertical else 44, "semi")
        lay = Image.new("RGBA", (W, int(cs * 2)), (0, 0, 0, 0))
        _text(ImageDraw.Draw(lay), (W / 2, cs), P["caption"], cs, (60, 40, 25, 255), weight="semi")
        f.alpha_composite(_alpha(lay, a), (0, int(y + fr.height + 20)))
    return f


@lru_cache(maxsize=4)
def _particles_seed(n, seed=7):
    rng = np.random.default_rng(seed)
    return rng.uniform(0, 1, (n, 5))


def particles(P, W, H, t):
    th = P.get("theme", "science")
    f = _bg(W, H, th).copy()
    acc, acc2 = theme(th)[2], theme(th)[3]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for x, y, sp, sz, hue in _particles_seed(140):
        yy = (y - t * 0.03 * (0.3 + sp)) % 1.0
        xx = (x + 0.02 * math.sin(t * (0.5 + sp) + hue * 6)) % 1.0
        r = 2 + 6 * sz
        col = acc if hue > 0.4 else acc2
        d.ellipse((xx * W - r, yy * H - r, xx * W + r, yy * H + r), fill=col + (int(80 + 140 * sp),))
    f.alpha_composite(lay.filter(ImageFilter.GaussianBlur(1.2)))
    f.alpha_composite(lay)
    rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    for k in range(5):
        a = t * 0.15 + k * 1.25
        cx, cy = W / 2, H * 0.4
        rd.polygon(
            [
                (cx, cy),
                (cx + math.cos(a) * W * 1.4, cy + math.sin(a) * W * 1.4),
                (cx + math.cos(a + 0.12) * W * 1.4, cy + math.sin(a + 0.12) * W * 1.4),
            ],
            fill=acc + (18,),
        )
    f.alpha_composite(rays.filter(ImageFilter.GaussianBlur(30)))
    if P.get("text"):
        k = _ease_back((t - 0.2) / 0.5)
        if k > 0:
            size = _fit_size(P["text"], W * 0.84, int(W * (0.14 if H > W else 0.09)))
            tl = Image.new("RGBA", (W, int(size * 2.2)), (0, 0, 0, 0))
            _text(ImageDraw.Draw(tl), (W / 2, size), P["text"], size, (255, 255, 255, 255), stroke=3)
            gl = tl.filter(ImageFilter.GaussianBlur(16))
            sc = 0.8 + 0.2 * min(1, k)
            tl2 = Image.alpha_composite(gl, tl).resize((max(1, int(W * sc)), max(1, int(tl.height * sc))))
            f.alpha_composite(_alpha(tl2, min(1, k)), (int(W / 2 - tl2.width / 2), int(H * 0.4 - tl2.height / 2)))
    return f


def draw(sh, P, W, H, t, dur):
    if sh == "mg_kinetic":
        return kinetic(P, W, H, t)
    if sh == "mg_counter":
        return counter(P, W, H, t)
    if sh == "mg_timeline":
        return timeline(P, W, H, t)
    if sh == "mg_chart":
        return chart(P, W, H, t)
    if sh == "mg_callout":
        return callout(P, W, H, t, dur)
    if sh == "mg_parallax":
        return parallax(P, W, H, t, dur)
    if sh == "mg_split":
        return split(P, W, H, t, dur)
    if sh == "mg_archive":
        return archive(P, W, H, t, dur)
    if sh == "mg_particles":
        return particles(P, W, H, t)
    raise ValueError(f"unknown motion component {sh}")
