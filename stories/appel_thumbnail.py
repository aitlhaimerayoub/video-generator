"""Thumbnail (1080x1920) for « L'appel venu de l'au-delà… » using the noir renderer."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PIL import Image, ImageDraw, ImageFilter
from ggt import config
from ggt.render import noir as N, style as S

W, H = 1080, 1920
spec = {
    "shot": "phone",
    "frames": 1,
    "id": 0,
    "noir": {
        "mode": "incoming",
        "ringing": [[0, 9]],
        "label": "Mon numéro",
        "phone_scale": 0.78,
        "phone_y": 0.645,
        "handheld": 0.0,
        "status_time": "03:00",
        "grain": 0.25,
    },
}
f = next(N.noir_frames(spec, W, H, 30, times=[0.21]))
d = ImageDraw.Draw(f)
for text, y, size, col in [
    ("L'APPEL", 0.085, 170, (255, 255, 255)),
    ("VENU DE", 0.165, 110, (255, 255, 255)),
    ("L'AU-DELÀ…", 0.235, 150, (255, 60, 50)),
]:
    fnt = S.font(S.FONT_TITLE, size)
    x = (W - fnt.getlength(text)) / 2
    glow = Image.new("RGBA", f.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((x, y * H), text, font=fnt, fill=col + (200,))
    f.alpha_composite(glow.filter(ImageFilter.GaussianBlur(18)))
    d.text((x, y * H), text, font=fnt, fill=col + (255,), stroke_width=6, stroke_fill=(0, 0, 0, 255))
out = config.OUTPUT / "Appel_Au_Dela_Short" / "thumbnail.png"
out.parent.mkdir(parents=True, exist_ok=True)
f.convert("RGB").save(out)
print(out)
