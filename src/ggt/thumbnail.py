"""YouTube thumbnail (1280x720): dramatic highlighted map + bold headline."""

import re

from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

from .render import style as S
from .render.basemap import render_base, render_highlight
from .render.scenes import Camera
from .planner import view_for

STOP = {
    "the",
    "a",
    "an",
    "of",
    "and",
    "to",
    "in",
    "on",
    "is",
    "are",
    "why",
    "how",
    "what",
    "its",
    "it",
    "has",
    "have",
    "for",
    "with",
    "so",
    "this",
    "that",
    "from",
    "by",
    "really",
}


def headline(topic, main_name):
    t = topic.strip().rstrip("?.!")
    if ":" in t:
        a, b = [x.strip() for x in t.split(":", 1)]
        return a.upper(), b.upper()
    words = [w for w in re.findall(r"[A-Za-z0-9'%-]+", t)]
    key = [w for w in words if w.lower() not in STOP]
    big = main_name.upper() if main_name.lower() in t.lower() else " ".join(key[:2]).upper()
    rest = [w for w in key if w.lower() not in main_name.lower().split()]
    small = " ".join(rest[:4]).upper()
    if topic.strip().lower().startswith(("why", "how", "what")):
        small = (topic.split()[0].upper() + " " + small).strip() + "?"
    return big, small


def _fit(text, fontname, max_w, start):
    size = start
    while size > 30:
        f = S.font(fontname, size)
        if f.getlength(text) <= max_w:
            return f
        size -= 4
    return S.font(fontname, size)


def make_thumbnail(world, proj, script, topic, out_path):
    W, H = 1280, 720
    main = script["main"]
    c = world.by_a3[main]
    v = view_for(world, [main], W / H, pad=0.18)
    cx, cy, w = v
    cam = Camera(cx + w * 0.16, cy, w, W, H)  # country sits right of centre, text left
    r = cam.world_rect()
    pad = (r[2] - r[0]) * 0.02
    region = (r[0] - pad, r[1] - pad, r[2] + pad, r[3] + pad)
    scale = W / w
    base = render_base(proj, region, scale, out_h=900)
    frame = Image.new("RGB", (W, H), S.OCEAN)
    base.draw(frame, cam)
    frame = ImageEnhance.Contrast(frame).enhance(1.15).convert("RGBA")
    hl = render_highlight(proj, [main], region, scale, S.ACCENT, out_h=1300, fill_alpha=0.78)
    hl.draw(frame, cam)
    glow = frame.filter(ImageFilter.GaussianBlur(18))
    frame = Image.blend(frame, glow, 0.18)
    # left gradient for text legibility
    grad = Image.linear_gradient("L").rotate(90, expand=True).resize((W, H))
    grad = grad.point(lambda p: int(min(255, p * 1.25)))
    dark = Image.new("RGBA", (W, H), (3, 7, 15, 255))
    dark.putalpha(grad.point(lambda p: int(p * 0.92)))
    frame.alpha_composite(dark)
    big, small = headline(topic, c.short)
    d = ImageDraw.Draw(frame)
    max_w = int(W * 0.56)
    fb = _fit(big, S.FONT_THUMB, max_w, 170)
    fs = _fit(small, S.FONT_THUMB, max_w, 78) if small else None
    y = 150 if small else 230
    for dx, dy in ((0, 6),):
        d.text((60 + dx, y + dy), big, font=fb, fill=(0, 0, 0, 200))
    d.text((60, y), big, font=fb, fill=S.rgba(S.ACCENT), stroke_width=3, stroke_fill=(10, 10, 10, 255))
    if small:
        sy = y + fb.size + 20
        lines = _wrap(small, fs, max_w)[:2]
        for ln in lines:
            d.text((62, sy), ln, font=fs, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 255))
            sy += int(fs.size * 1.08)
    # small accent bar
    d.rectangle((62, y - 26, 62 + 150, y - 16), fill=S.rgba(S.ACCENT2))
    frame.convert("RGB").save(out_path, quality=92)
    return out_path


def _wrap(text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if fnt.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines
