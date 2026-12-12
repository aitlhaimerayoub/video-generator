"""Thumbnail for the Edison Short (1080x1920), drawn with the same cartoon engine as the video."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ggt.render import stage as ST
from ggt.render.characters import Character, place
from ggt import config

W, H = 1080, 1920
f = ST.background("burst", W, H).convert("RGBA")
ST.draw_hanging_bulb(f, W, H, 0.4, "on", (0.5, 0.40), 1.25, 1.0)
place(f, Character("edison", 760), {"action": "cheer", "expr": "shocked", "soot": True, "frazzled": True, "t": 0.3}, 0.30 * W, 0.84 * H)
place(f, Character("swan", 700), {"action": "point", "point_deg": -20, "expr": "smug", "facing": -1, "t": 0.3}, 0.74 * W, 0.84 * H)
for text, y, size, col, stroke in [("إديسون", 0.105, 150, (255, 255, 255), (20, 14, 10)),
                                   ("لم يخترع المصباح؟!", 0.205, 104, (255, 214, 64), (20, 14, 10))]:
    img = ST.meme_caption(text, W, size, col, stroke)
    f.alpha_composite(img, (int(W / 2 - img.width / 2), int(y * H - img.height / 2)))
out = Path(sys.argv[1]) if len(sys.argv) > 1 else config.OUTPUT / "Thomas_Edison_Short" / "thumbnail.png"
f.convert("RGB").save(out)
print(out)
