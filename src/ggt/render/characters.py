"""Original 2D chibi character rig (procedural vector drawing with Pillow).

One parametric rig = one consistent art style. Each character is a fixed "design" (palette + parts),
so a character looks identical in every scene; only the pose changes (walk, point, wave, talk, idle).
Rendered with a thick white sticker outline and a soft shadow.

Historical notes on the designs (artistic interpretation, kept deliberately simple):
  * The Almoravids were known as al-mulaththamun ("the veiled ones"): Sanhaja men wore the litham
    (face veil). Yusuf wears it lowered under the chin so his face stays readable; soldiers wear it up.
  * Colours of garments are not documented; neutral wool / undyed / indigo tones are used.
  * The round hide shield (lamt / daraqa lamtiyya) is attested for Saharan Sanhaja warriors.
"""

import math

from PIL import Image, ImageDraw, ImageFilter, ImageOps

SKIN = {"brown": (172, 118, 82), "tan": (196, 146, 104), "light": (216, 170, 128), "fair": (240, 202, 172), "rosy": (236, 190, 160)}

DESIGNS = {
    "yusuf": {
        "skin": "brown",
        "turban": (238, 230, 210),
        "turban_shade": (204, 192, 166),
        "litham": (52, 64, 112),
        "litham_up": False,
        "tunic": (214, 196, 160),
        "tunic_shade": (184, 164, 126),
        "cloak": (112, 62, 44),
        "cloak_trim": (214, 170, 72),
        "belt": (150, 104, 52),
        "boots": (92, 58, 36),
        "beard": (58, 44, 38),
        "beard_grey": True,
        "brows": (48, 36, 30),
        "prop": None,
        "scale": 1.0,
        "cheeks": True,
    },
    "soldier": {
        "skin": "brown",
        "turban": (60, 70, 110),
        "turban_shade": (44, 52, 86),
        "litham": (60, 70, 110),
        "litham_up": True,
        "tunic": (156, 120, 80),
        "tunic_shade": (128, 96, 62),
        "cloak": None,
        "cloak_trim": None,
        "belt": (90, 60, 34),
        "boots": (80, 52, 32),
        "beard": None,
        "brows": (40, 30, 26),
        "prop": "lance_shield",
        "scale": 0.92,
    },
    "messenger": {
        "skin": "tan",
        "turban": (230, 214, 176),
        "turban_shade": (198, 180, 140),
        "litham": (230, 214, 176),
        "litham_up": False,
        "tunic": (120, 140, 104),
        "tunic_shade": (96, 114, 82),
        "cloak": None,
        "cloak_trim": None,
        "belt": (130, 90, 50),
        "boots": (96, 64, 40),
        "beard": None,
        "brows": (52, 38, 30),
        "prop": "scroll",
        "scale": 0.9,
    },
    "scholar": {
        "skin": "light",
        "turban": (246, 244, 236),
        "turban_shade": (214, 210, 196),
        "litham": None,
        "litham_up": False,
        "tunic": (236, 232, 220),
        "tunic_shade": (206, 200, 186),
        "cloak": (60, 92, 96),
        "cloak_trim": None,
        "belt": (160, 130, 80),
        "boots": (110, 80, 52),
        "beard": (70, 56, 46),
        "beard_grey": False,
        "brows": (60, 46, 36),
        "prop": "book",
        "scale": 0.95,
    },
    "civilian": {
        "skin": "tan",
        "turban": (196, 72, 56),
        "turban_shade": (160, 56, 44),
        "litham": None,
        "litham_up": False,
        "cap": True,
        "tunic": (202, 178, 132),
        "tunic_shade": (172, 148, 104),
        "cloak": None,
        "cloak_trim": None,
        "belt": (130, 90, 50),
        "boots": (96, 64, 40),
        "beard": None,
        "brows": (52, 38, 30),
        "prop": "basket",
        "scale": 0.88,
    },
}

# 19th-century / modern designs (used by the Edison short)
DESIGNS.update(
    {
        # Edison c. 1879: clean-shaven, dark hair, waistcoat and bow tie in the Menlo Park lab
        "edison": {
            "skin": "fair",
            "headwear": "hair_parted",
            "hair": (66, 50, 40),
            "turban": None,
            "turban_shade": None,
            "litham": None,
            "tunic": (60, 64, 82),
            "tunic_shade": (44, 48, 64),
            "cloak": None,
            "cloak_trim": None,
            "suit": True,
            "vest": (150, 134, 110),
            "shirt": (246, 244, 236),
            "tie": (30, 30, 36),
            "belt": None,
            "pants": (48, 50, 62),
            "boots": (36, 30, 28),
            "beard": None,
            "brows": (56, 42, 34),
            "prop": None,
            "scale": 1.0,
        },
        "assistant": {
            "skin": "rosy",
            "headwear": "hair_messy",
            "hair": (150, 104, 60),
            "turban": None,
            "turban_shade": None,
            "litham": None,
            "tunic": (238, 234, 222),
            "tunic_shade": (210, 204, 190),
            "cloak": None,
            "cloak_trim": None,
            "apron": (122, 84, 52),
            "belt": None,
            "pants": (84, 70, 58),
            "boots": (56, 42, 32),
            "beard": None,
            "moustache": (120, 80, 46),
            "brows": (110, 76, 46),
            "prop": None,
            "scale": 0.94,
        },
        "swan": {
            "skin": "rosy",
            "headwear": "hair_bald",
            "hair": (210, 206, 198),
            "turban": None,
            "turban_shade": None,
            "litham": None,
            "tunic": (104, 78, 60),
            "tunic_shade": (84, 62, 48),
            "cloak": None,
            "cloak_trim": None,
            "suit": True,
            "vest": (190, 170, 130),
            "shirt": (246, 244, 236),
            "tie": (120, 40, 36),
            "belt": None,
            "pants": (70, 56, 46),
            "boots": (40, 32, 28),
            "beard": (220, 216, 208),
            "beard_long": True,
            "brows": (200, 196, 188),
            "prop": None,
            "scale": 1.0,
        },
        "woman_1880": {
            "skin": "fair",
            "headwear": "bonnet",
            "hair": (96, 62, 40),
            "bonnet": (226, 214, 236),
            "turban": None,
            "turban_shade": None,
            "litham": None,
            "tunic": (130, 84, 120),
            "tunic_shade": (108, 66, 100),
            "dress": True,
            "cloak": None,
            "cloak_trim": None,
            "belt": None,
            "boots": (50, 36, 30),
            "beard": None,
            "brows": (90, 60, 40),
            "prop": "candle",
            "scale": 0.92,
        },
        "man_1880": {
            "skin": "tan",
            "headwear": "hair_parted",
            "hair": (40, 32, 28),
            "turban": None,
            "turban_shade": None,
            "litham": None,
            "tunic": (96, 70, 52),
            "tunic_shade": (78, 56, 42),
            "cloak": None,
            "cloak_trim": None,
            "suit": True,
            "vest": (170, 150, 110),
            "shirt": (240, 236, 224),
            "tie": (40, 40, 40),
            "belt": None,
            "pants": (60, 50, 42),
            "boots": (36, 30, 26),
            "beard": None,
            "moustache": (40, 32, 28),
            "brows": (40, 32, 28),
            "prop": "candle",
            "scale": 0.96,
        },
        "teen": {
            "skin": "tan",
            "headwear": "hair_messy",
            "hair": (34, 28, 26),
            "turban": None,
            "turban_shade": None,
            "litham": None,
            "tunic": (112, 86, 170),
            "tunic_shade": (92, 68, 146),
            "hoodie": True,
            "cloak": None,
            "cloak_trim": None,
            "belt": None,
            "pants": (56, 70, 104),
            "boots": (236, 236, 236),
            "beard": None,
            "brows": (34, 28, 26),
            "prop": "phone",
            "scale": 0.92,
        },
    }
)
# second lab assistant (different hair / skin / apron) so the team doesn't look like clones
DESIGNS["assistant_2"] = {
    **DESIGNS["assistant"],
    "skin": "tan",
    "hair": (44, 34, 30),
    "moustache": None,
    "brows": (44, 34, 30),
    "apron": (70, 96, 120),
    "tunic": (226, 232, 238),
    "scale": 0.9,
}

OUTLINE = (60, 36, 24, 255)


def _rot(p, ang, c=(0, 0)):
    s, co = math.sin(ang), math.cos(ang)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * co - y * s, c[1] + x * s + y * co)


def _capsule(p0, p1, w, n=10):
    """Polygon of a rounded limb (stadium shape) between two points."""
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    pts = []
    for i in range(n + 1):
        a = ang - math.pi / 2 + math.pi * i / n
        pts.append((p1[0] + math.cos(a) * w / 2, p1[1] + math.sin(a) * w / 2))
    for i in range(n + 1):
        a = ang + math.pi / 2 + math.pi * i / n
        pts.append((p0[0] + math.cos(a) * w / 2, p0[1] + math.sin(a) * w / 2))
    return pts


def _ell(d, cx, cy, rx, ry, fill, outline=None, width=0):
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=fill, outline=outline, width=width)


class Character:
    """A reusable character design. render(pose) -> (RGBA sprite, (anchor_x, anchor_y) of the feet)."""

    def __init__(self, design="yusuf", height_px=240):
        self.name = design
        self.D = DESIGNS.get(design, DESIGNS["civilian"])
        self.height_px = height_px * self.D.get("scale", 1.0)
        # Optional art pack: assets/characters/<design>/<action>.png (transparent PNG, character facing right,
        # feet at the bottom centre). If present it replaces the procedural drawing for that action, so an
        # artist's hand-drawn sprites can be dropped in without code changes.
        from .. import config

        self.pack = {}
        folder = config.ASSETS / "characters" / design
        if folder.is_dir():
            for f in folder.glob("*.png"):
                self.pack[f.stem] = Image.open(f).convert("RGBA")

    # ---------------------------------------------------------------- drawing
    def _draw(self, pose):
        ss = 2
        K = self.height_px * ss / 100.0  # px per rig unit
        Wc, Hc = int(130 * K), int(170 * K)
        ox, oy = Wc / 2, Hc - 8 * K  # feet position in canvas
        img = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        self._fx = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))  # glows drawn outside the sticker outline
        self._fxd = ImageDraw.Draw(self._fx)
        D = self.D
        skin = SKIN[D["skin"]]
        lw = max(1, int(1.6 * K / 2))

        def P(x, y):
            return (ox + x * K, oy + y * K)

        t = pose.get("t", 0.0)
        act = pose.get("action", "idle")
        walk = act == "walk"
        ph = t * 2 * math.pi * pose.get("step_rate", 1.7)
        bob = (abs(math.sin(ph)) * -2.2) if walk else math.sin(t * 2.2) * 0.6
        lean = 0.04 if walk else 0.0
        leg_sw = math.sin(ph) * 0.45 if walk else 0.0
        hip = (0, -27 + bob)

        # ---- legs + boots
        for side, sgn in ((-1, 1), (1, -1)):
            a = sgn * leg_sw
            h = (hip[0] + side * 6, hip[1])
            foot = _rot((h[0], h[1] + 24), a, h)
            base_col = D.get("pants") or D["tunic_shade"]
            col = tuple(max(0, c - 18) for c in base_col) if side < 0 else base_col
            d.polygon([P(*q) for q in _capsule(h, foot, 9.5)], fill=col, outline=OUTLINE, width=lw)
            _ell(d, *P(foot[0] + 2.5, foot[1] + 1), 7.5 * K, 4.2 * K, D["boots"], OUTLINE, lw)

        sh_y = -55 + bob
        # ---- cloak (behind body)
        if D.get("cloak"):
            cl = [P(-15, sh_y - 1), P(15, sh_y - 1), P(25 + leg_sw * 3, -15 + bob), P(-25 + leg_sw * 3, -15 + bob)]
            d.polygon(cl, fill=D["cloak"], outline=OUTLINE, width=lw)
        # ---- back arm (drawn before body)
        self._arm(d, P, K, lw, pose, side=-1, sh=(-14, sh_y + 3), walk_phase=ph if walk else None)
        # ---- tunic / body
        body = [P(-15, sh_y), P(15, sh_y), P(20, -24 + bob), P(17, -19 + bob), P(-17, -19 + bob), P(-20, -24 + bob)]
        d.polygon(body, fill=D["tunic"], outline=OUTLINE, width=lw)
        d.polygon([P(2, sh_y + 2), P(15, sh_y), P(20, -24 + bob), P(17, -19 + bob), P(6, -19 + bob)], fill=D["tunic_shade"])
        d.line(
            [P(-15, sh_y), P(15, sh_y), P(20, -24 + bob), P(17, -19 + bob), P(-17, -19 + bob), P(-20, -24 + bob), P(-15, sh_y)],
            fill=OUTLINE,
            width=lw,
            joint="curve",
        )
        if D.get("dress"):  # long skirt down to the ankles
            d.polygon([P(-17, -36 + bob), P(17, -36 + bob), P(25, -4), P(-25, -4)], fill=D["tunic"], outline=OUTLINE, width=lw)
            d.polygon([P(3, -36 + bob), P(17, -36 + bob), P(25, -4), P(8, -4)], fill=D["tunic_shade"])
            d.line([P(-25, -4), P(25, -4)], fill=OUTLINE, width=lw)
        if D.get("suit"):  # shirt, waistcoat, lapels and bow tie
            d.polygon([P(-6, sh_y + 1), P(6, sh_y + 1), P(3, -30 + bob), P(-3, -30 + bob)], fill=D["shirt"])
            d.polygon([P(-9, sh_y + 6), P(9, sh_y + 6), P(8, -25 + bob), P(-8, -25 + bob)], fill=D["vest"], outline=OUTLINE, width=lw)
            d.polygon([P(-3, sh_y + 6), P(3, sh_y + 6), P(0, sh_y + 13)], fill=D["shirt"])
            for by in (-44, -38, -32):
                _ell(d, *P(0, by + bob), 1.0 * K, 1.0 * K, (60, 50, 40))
            d.line([P(-15, sh_y), P(-6, sh_y + 14), P(-9, -24 + bob)], fill=OUTLINE, width=lw)
            d.line([P(15, sh_y), P(6, sh_y + 14), P(9, -24 + bob)], fill=OUTLINE, width=lw)
            d.polygon([P(-5, sh_y - 1), P(0, sh_y + 2), P(-5, sh_y + 5)], fill=D["tie"])
            d.polygon([P(5, sh_y - 1), P(0, sh_y + 2), P(5, sh_y + 5)], fill=D["tie"])
            _ell(d, *P(0, sh_y + 2), 1.4 * K, 1.4 * K, D["tie"])
        if D.get("apron"):
            d.polygon([P(-11, sh_y + 6), P(11, sh_y + 6), P(15, -20 + bob), P(-15, -20 + bob)], fill=D["apron"], outline=OUTLINE, width=lw)
            d.line([P(-11, sh_y + 6), P(-14, sh_y)], fill=D["apron"], width=int(1.6 * K))
            d.line([P(11, sh_y + 6), P(14, sh_y)], fill=D["apron"], width=int(1.6 * K))
        if D.get("hoodie"):
            d.rounded_rectangle([P(-10, -36 + bob), P(10, -27 + bob)], radius=int(2 * K), fill=D["tunic_shade"], outline=OUTLINE, width=lw)
            d.line([P(-4, sh_y + 1), P(-4, sh_y + 12)], fill=(240, 240, 240), width=max(1, int(K)))
            d.line([P(4, sh_y + 1), P(4, sh_y + 12)], fill=(240, 240, 240), width=max(1, int(K)))
        if D.get("belt"):
            d.rounded_rectangle([P(-18, -37 + bob), P(18, -32 + bob)], radius=int(2 * K), fill=D["belt"], outline=OUTLINE, width=lw)
        if D.get("cloak_trim"):
            d.line([P(-15, sh_y), P(-21, -18 + bob)], fill=D["cloak_trim"], width=int(2.4 * K))
            d.line([P(15, sh_y), P(21, -18 + bob)], fill=D["cloak_trim"], width=int(2.4 * K))
        if D.get("prop") == "scroll":  # satchel strap + bag
            d.line([P(-13, sh_y), P(14, -34 + bob)], fill=(110, 72, 40), width=int(2.6 * K))
            d.rounded_rectangle([P(9, -36 + bob), P(21, -26 + bob)], radius=int(2 * K), fill=(140, 96, 54), outline=OUTLINE, width=lw)

        # ---- head
        hx, hy = 0 + lean * 20, -79 + bob
        R = 23
        hw = D.get("headwear") or ("cap" if D.get("cap") else ("turban" if D.get("turban") else None))
        if D.get("hoodie"):
            _ell(d, *P(hx, hy + 2), 29 * K, 28 * K, D["tunic"], OUTLINE, lw)
        if hw == "bonnet":
            _ell(d, *P(hx, hy - 2), 30 * K, 29 * K, D["bonnet"], OUTLINE, lw)
        if hw == "turban":  # turban tail hanging behind the head
            d.polygon(
                [P(hx - 21, hy - 12), P(hx - 27, hy + 6), P(hx - 23, hy + 14), P(hx - 18, hy + 2)],
                fill=D["turban_shade"],
                outline=OUTLINE,
                width=lw,
            )
        if D.get("litham") and not D.get("litham_up"):  # lowered veil wrapped around the neck
            d.ellipse([P(hx - 17, hy + 14), P(hx + 17, hy + 28)], fill=D["litham"], outline=OUTLINE, width=lw)
        _ell(d, *P(hx - R + 1, hy + 2), 5 * K, 6 * K, skin, OUTLINE, lw)  # ears
        _ell(d, *P(hx + R - 1, hy + 2), 5 * K, 6 * K, skin, OUTLINE, lw)
        _ell(d, *P(hx, hy), R * K, R * 0.98 * K, skin, OUTLINE, lw)
        # beard
        if D.get("beard"):
            bpts = [
                P(hx - 19, hy + 4),
                P(hx - 17, hy + 13),
                P(hx - 9, hy + 20.5),
                P(hx, hy + 22.5),
                P(hx + 9, hy + 20.5),
                P(hx + 17, hy + 13),
                P(hx + 19, hy + 4),
                P(hx + 15, hy + 9),
                P(hx + 9, hy + 14.5),
                P(hx, hy + 15.5),
                P(hx - 9, hy + 14.5),
                P(hx - 15, hy + 9),
            ]
            d.polygon(bpts, fill=D["beard"], outline=OUTLINE, width=lw)
            if D.get("beard_grey"):  # a few grey strands (he was in his seventies at al-Zallaqa)
                for gx in (-12, 12):
                    d.line([P(hx + gx, hy + 11), P(hx + gx * 0.75, hy + 16)], fill=(160, 154, 146), width=max(1, int(1.0 * K)))
            d.line([P(hx - 7, hy + 8.2), P(hx - 1.5, hy + 7.0)], fill=D["beard"], width=int(2.6 * K))  # moustache
            d.line([P(hx + 1.5, hy + 7.0), P(hx + 7, hy + 8.2)], fill=D["beard"], width=int(2.6 * K))
        if D.get("beard_long"):
            d.polygon(
                [
                    P(hx - 18, hy + 6),
                    P(hx - 14, hy + 22),
                    P(hx - 6, hy + 34),
                    P(hx, hy + 37),
                    P(hx + 6, hy + 34),
                    P(hx + 14, hy + 22),
                    P(hx + 18, hy + 6),
                    P(hx + 9, hy + 14),
                    P(hx, hy + 15),
                    P(hx - 9, hy + 14),
                ],
                fill=D["beard"],
                outline=OUTLINE,
                width=lw,
            )
        if D.get("moustache"):
            d.line([P(hx - 7, hy + 8.2), P(hx - 1, hy + 6.8)], fill=D["moustache"], width=int(2.6 * K))
            d.line([P(hx + 1, hy + 6.8), P(hx + 7, hy + 8.2)], fill=D["moustache"], width=int(2.6 * K))
        expr = pose.get("expr", "neutral")
        if pose.get("soot"):
            for sx_, sy_, r_ in ((-10, 4, 6), (9, -6, 5), (2, 12, 4), (-14, -9, 4)):
                _ell(d, *P(hx + sx_, hy + sy_), r_ * K, r_ * 0.7 * K, (70, 60, 56, 170))
        if expr != "neutral":
            self._face_expr(d, P, K, lw, hx, hy, expr, t)
        else:
            gaze = pose.get("gaze", 0.0)
            blink = (t % 3.7) < 0.12
            for ex in (-8.5, 8.5):
                if blink:
                    d.line([P(hx + ex - 4, hy - 2), P(hx + ex + 4, hy - 2)], fill=(40, 28, 22), width=int(1.8 * K))
                else:
                    _ell(d, *P(hx + ex, hy - 2), 5.2 * K, 6.4 * K, (255, 255, 255), (40, 28, 22), lw)
                    _ell(d, *P(hx + ex + gaze * 1.6, hy - 1.2), 3.4 * K, 4.2 * K, (52, 34, 24))
                    _ell(d, *P(hx + ex + gaze * 1.6 - 1.1, hy - 2.6), 1.2 * K, 1.2 * K, (255, 255, 255))
            brow = pose.get("brow", 0.0)
            for ex, sgn in ((-8.5, -1), (8.5, 1)):
                d.line(
                    [P(hx + ex - 4.5, hy - 10 - brow * sgn * 0.6), P(hx + ex + 4.5, hy - 10 + brow * sgn * 0.6)],
                    fill=D["brows"],
                    width=int(2.2 * K),
                )
        if D.get("cheeks", True) and expr not in ("tired",):
            for cx in (-14, 14):
                _ell(d, *P(hx + cx, hy + 6), 4 * K, 2.4 * K, (226, 120, 100, 150 if expr in ("happy", "smug") else 110))
        if expr != "neutral":
            pass
        elif D.get("litham_up"):  # veil covering mouth and nose: only the eyes show
            d.polygon(
                [P(hx - 21, hy + 2), P(hx + 21, hy + 2), P(hx + 19, hy + 16), P(hx, hy + 24), P(hx - 19, hy + 16)],
                fill=D["litham"],
                outline=OUTLINE,
                width=lw,
            )
            d.line([P(hx - 12, hy + 9), P(hx + 12, hy + 9)], fill=tuple(max(0, c - 25) for c in D["litham"]), width=max(1, int(1.2 * K)))
        else:
            d.arc([P(hx - 1.6, hy + 2), P(hx + 1.6, hy + 5)], 20, 160, fill=(120, 70, 50), width=max(1, int(1.2 * K)))  # nose
            talk = pose.get("mouth", 0.0)
            if talk > 0.15:
                _ell(d, *P(hx, hy + 11), 3.0 * K, (1.0 + 2.2 * talk) * K, (120, 40, 36), OUTLINE, lw)
                _ell(d, *P(hx, hy + 11.8 + talk * 0.8), 1.7 * K, 0.9 * K, (214, 110, 100))
            else:
                d.arc(
                    [P(hx - 4, hy + 7.5), P(hx + 4, hy + 12.5)],
                    20,
                    160,
                    fill=(90, 40, 34) if not D.get("beard") else (236, 210, 190),
                    width=int(1.6 * K),
                )
        # headwear / hair
        if hw == "hair_parted":
            hc = D["hair"]
            d.chord([P(hx - 24, hy - 26), P(hx + 24, hy + 6)], 180, 360, fill=hc, outline=OUTLINE, width=lw)
            d.polygon([P(hx - 24, hy - 10), P(hx - 21, hy + 4), P(hx - 18, hy - 8)], fill=hc, outline=OUTLINE, width=lw)  # sideburns
            d.polygon([P(hx + 24, hy - 10), P(hx + 21, hy + 4), P(hx + 18, hy - 8)], fill=hc, outline=OUTLINE, width=lw)
            d.polygon([P(hx - 6, hy - 24), P(hx - 2, hy - 10), P(hx - 22, hy - 9), P(hx - 21, hy - 18)], fill=hc)  # swept fringe
            d.line(
                [P(hx - 6, hy - 25), P(hx - 4, hy - 13)], fill=tuple(min(255, c + 50) for c in hc), width=max(1, int(1.2 * K))
            )  # parting
        elif hw == "hair_messy":
            hc = D["hair"]
            spikes = []
            for i in range(11):
                a = math.pi + math.pi * i / 10
                r = 25 + (5 if i % 2 else 0) + (6 if pose.get("frazzled") else 0) * (i % 3 == 0)
                spikes.append(P(hx + math.cos(a) * r, hy - 4 + math.sin(a) * r * 0.95))
            d.polygon(
                [P(hx + 24, hy - 2)] + spikes + [P(hx - 24, hy - 2), P(hx - 18, hy - 12), P(hx + 18, hy - 12)],
                fill=hc,
                outline=OUTLINE,
                width=lw,
            )
        elif hw == "hair_bald":
            hc = D["hair"]
            _ell(d, *P(hx - 21, hy - 4), 5 * K, 9 * K, hc, OUTLINE, lw)
            _ell(d, *P(hx + 21, hy - 4), 5 * K, 9 * K, hc, OUTLINE, lw)
            d.arc([P(hx - 10, hy - 20), P(hx + 2, hy - 14)], 200, 340, fill=(255, 255, 255, 160), width=int(1.6 * K))  # shine
        elif hw == "bonnet":
            d.chord([P(hx - 20, hy - 22), P(hx + 20, hy + 2)], 180, 360, fill=D["hair"])
            d.line(
                [P(hx - 18, hy + 22), P(hx - 6, hy + 30), P(hx + 6, hy + 30), P(hx + 18, hy + 22)], fill=(200, 80, 100), width=int(2 * K)
            )
        elif hw is None:
            pass
        elif D.get("cap"):
            d.chord([P(hx - 20, hy - 26), P(hx + 20, hy - 4)], 180, 360, fill=D["turban"], outline=OUTLINE, width=lw)
            d.rectangle([P(hx - 20, hy - 15.5), P(hx + 20, hy - 13)], fill=D["turban_shade"])
        elif hw == "turban":
            tb = [
                P(hx - 25, hy - 10),
                P(hx - 24, hy - 20),
                P(hx - 17, hy - 29),
                P(hx - 6, hy - 33),
                P(hx + 6, hy - 33),
                P(hx + 17, hy - 29),
                P(hx + 24, hy - 20),
                P(hx + 25, hy - 10),
                P(hx + 14, hy - 12.5),
                P(hx, hy - 13.5),
                P(hx - 14, hy - 12.5),
            ]
            d.polygon(tb, fill=D["turban"], outline=OUTLINE, width=lw)
            for k, (y0, y1) in enumerate(((-15, -23), (-20, -28), (-26, -31))):  # wrapped folds
                d.arc(
                    [P(hx - 22 + k * 3, hy + y1 - 4), P(hx + 22 - k * 3, hy + y0 + 4)], 200, 340, fill=D["turban_shade"], width=int(1.8 * K)
                )
            d.polygon([P(hx - 4, hy - 31), P(hx + 6, hy - 33.5), P(hx + 3, hy - 27)], fill=D["turban_shade"], outline=OUTLINE, width=lw)
        # ---- front arm (with prop / gesture)
        self._arm(d, P, K, lw, pose, side=1, sh=(14, sh_y + 3), walk_phase=(ph + math.pi) if walk else None)
        return img, (ox / ss, oy / ss), ss

    def _face_expr(self, d, P, K, lw, hx, hy, expr, t):
        """Meme-style expressions: shocked, smug, happy, cry, tired, determined, sweat."""
        D = self.D
        ink = (40, 28, 22)
        brows = D["brows"]
        W_ = (255, 255, 255)
        if expr == "shocked":
            for ex in (-8.5, 8.5):
                _ell(d, *P(hx + ex, hy - 3), 6.6 * K, 8.0 * K, W_, ink, lw)
                _ell(d, *P(hx + ex, hy - 2.5), 1.7 * K, 1.9 * K, (30, 20, 16))
                d.line([P(hx + ex - 5, hy - 15), P(hx + ex + 5, hy - 16 + (1 if ex > 0 else 0))], fill=brows, width=int(2.2 * K))
            _ell(d, *P(hx, hy + 12), 4.2 * K, 5.6 * K, (110, 34, 30), OUTLINE, lw)
        elif expr == "smug":
            for ex in (-8.5, 8.5):
                _ell(d, *P(hx + ex, hy - 2), 5.2 * K, 6.0 * K, W_, ink, lw)
                _ell(d, *P(hx + ex + 1.8, hy - 0.5), 3.0 * K, 3.6 * K, (52, 34, 24))
                d.chord(
                    [P(hx + ex - 5.6, hy - 8.6), P(hx + ex + 5.6, hy + 4)], 180, 360, fill=SKIN[D["skin"]], outline=ink, width=lw
                )  # half lids
            d.line([P(hx - 13, hy - 11), P(hx - 4, hy - 9)], fill=brows, width=int(2.2 * K))
            d.line([P(hx + 4, hy - 9.5), P(hx + 13, hy - 13)], fill=brows, width=int(2.2 * K))
            d.line([P(hx - 4, hy + 10), P(hx + 2, hy + 10.5), P(hx + 7, hy + 7.5)], fill=(90, 40, 34), width=int(1.8 * K), joint="curve")
        elif expr == "happy":
            for ex in (-8.5, 8.5):
                d.arc([P(hx + ex - 5, hy - 6), P(hx + ex + 5, hy + 2)], 200, 340, fill=ink, width=int(2.2 * K))
                d.line([P(hx + ex - 4.5, hy - 12.5), P(hx + ex + 4.5, hy - 12.5)], fill=brows, width=int(2 * K))
            d.chord([P(hx - 8, hy + 4), P(hx + 8, hy + 17)], 0, 180, fill=(120, 40, 36), outline=OUTLINE, width=lw)
            d.chord([P(hx - 5, hy + 10), P(hx + 5, hy + 17)], 0, 180, fill=(220, 110, 100))
            d.rectangle([P(hx - 6.5, hy + 10.4), P(hx + 6.5, hy + 11.8)], fill=(255, 255, 255))
        elif expr == "cry":
            for ex in (-8.5, 8.5):
                d.arc([P(hx + ex - 5, hy - 4), P(hx + ex + 5, hy + 4)], 200, 340, fill=ink, width=int(2.2 * K))
                d.line(
                    [P(hx + ex - 4.5, hy - 9 + (2 if ex < 0 else -0)), P(hx + ex + 4.5, hy - 11 + (0 if ex < 0 else 2))],
                    fill=brows,
                    width=int(2 * K),
                )
                flow = (t * 30) % 10
                d.polygon(
                    [
                        P(hx + ex - 2.5, hy),
                        P(hx + ex + 2.5, hy),
                        P(hx + ex + 3.5, hy + 16 + flow * 0.3),
                        P(hx + ex - 3.5, hy + 16 + flow * 0.3),
                    ],
                    fill=(120, 190, 240, 220),
                )
            d.polygon(
                [P(hx - 6, hy + 14), P(hx + 6, hy + 14), P(hx + 4, hy + 9), P(hx - 4, hy + 9)],
                fill=(110, 34, 30),
                outline=OUTLINE,
                width=lw,
            )
        elif expr == "tired":
            for ex in (-8.5, 8.5):
                _ell(d, *P(hx + ex, hy - 2), 5.2 * K, 6.0 * K, W_, ink, lw)
                _ell(d, *P(hx + ex, hy + 0.5), 2.8 * K, 3.0 * K, (52, 34, 24))
                d.chord([P(hx + ex - 5.6, hy - 8.4), P(hx + ex + 5.6, hy + 6)], 180, 360, fill=SKIN[D["skin"]], outline=ink, width=lw)
                d.arc([P(hx + ex - 5, hy + 1), P(hx + ex + 5, hy + 8)], 20, 160, fill=(130, 90, 140), width=int(1.6 * K))
                d.arc([P(hx + ex - 4, hy + 3), P(hx + ex + 4, hy + 9)], 20, 160, fill=(130, 90, 140), width=int(1.2 * K))
            d.line([P(hx - 4, hy + 12), P(hx + 4, hy + 12)], fill=(90, 40, 34), width=int(1.8 * K))
        elif expr == "determined":
            for ex in (-8.5, 8.5):
                _ell(d, *P(hx + ex, hy - 2), 5.2 * K, 6.2 * K, W_, ink, lw)
                _ell(d, *P(hx + ex + 1, hy - 1.5), 3.2 * K, 4.0 * K, (52, 34, 24))
                _ell(d, *P(hx + ex, hy - 3), 1.1 * K, 1.1 * K, W_)
            d.line([P(hx - 13, hy - 12), P(hx - 4, hy - 9)], fill=brows, width=int(2.6 * K))
            d.line([P(hx + 4, hy - 9), P(hx + 13, hy - 12)], fill=brows, width=int(2.6 * K))
            d.arc([P(hx - 5, hy + 6), P(hx + 5, hy + 12)], 20, 160, fill=(90, 40, 34), width=int(1.8 * K))
        if expr in ("shocked", "determined") or self.D.get("sweat"):
            pass
        d.arc([P(hx - 1.6, hy + 2), P(hx + 1.6, hy + 5)], 20, 160, fill=(150, 90, 70), width=max(1, int(1.2 * K)))  # nose

    def _arm(self, d, P, K, lw, pose, side, sh, walk_phase=None):
        """Arm direction is a screen angle: 0 = right (+x, the way the character faces), 90 = down, -90 = up."""
        D = self.D
        skin = SKIN[D["skin"]]
        act = pose.get("action", "idle")
        t = pose.get("t", 0.0)
        L = 21
        deg = 100 if side < 0 else 78
        if walk_phase is not None:
            deg = 90 + 32 * math.sin(walk_phase)
        if side == 1:
            if act == "point":
                deg = pose.get("point_deg", -35)
            elif act == "wave":
                deg = -75 + 25 * math.sin(t * 9)
            elif act == "talk":
                deg = 20 + 22 * math.sin(t * 3.1)
            elif act == "cheer":
                deg = -60 + 15 * math.sin(t * 10)
            elif act == "hold":
                deg = -10
        elif act == "cheer":
            deg = -120 - 15 * math.sin(t * 10)
        elif act == "talk":
            deg = 105 + 6 * math.sin(t * 2.3 + 1)
        a = math.radians(deg)
        hand = (sh[0] + math.cos(a) * L, sh[1] + math.sin(a) * L)
        sleeve = D["tunic_shade"] if side < 0 else D["tunic"]
        prop = D.get("prop")
        if side == -1 and prop == "lance_shield":
            hand = (sh[0] - 4, sh[1] + L * 0.9)
            d.line([P(hand[0], hand[1] + 28), P(hand[0] + 1.5, hand[1] - 92)], fill=(110, 76, 44), width=int(2.6 * K))
            d.polygon(
                [P(hand[0] + 1.5, hand[1] - 104), P(hand[0] - 2.5, hand[1] - 91), P(hand[0] + 5.5, hand[1] - 91)],
                fill=(196, 200, 204),
                outline=OUTLINE,
                width=lw,
            )
        d.polygon([P(*q) for q in _capsule(sh, hand, 9)], fill=sleeve, outline=OUTLINE, width=lw)
        _ell(d, *P(*hand), 4.6 * K, 4.6 * K, skin, OUTLINE, lw)
        if side == 1 and act == "point":
            tip = (hand[0] + math.cos(a) * 7, hand[1] + math.sin(a) * 7)
            d.polygon([P(*q) for q in _capsule(hand, tip, 3.2)], fill=skin, outline=OUTLINE, width=lw)
        held = pose.get("hold_prop") or prop
        if side == 1 and held in ("bulb", "bulb_on", "bulb_off") and act in ("hold", "cheer", "idle", "talk"):
            on = held == "bulb_on" or pose.get("bulb_on")
            cx, cy = hand[0] + 1, hand[1] - 9
            if on:
                for rr, al in ((30, 30), (20, 50), (13, 80)):
                    _ell(self._fxd, *P(cx, cy), rr * K, rr * K, (255, 236, 140, al))
            _ell(d, *P(cx, cy), 7.5 * K, 8 * K, (255, 244, 170) if on else (220, 232, 236), OUTLINE, lw)
            d.line(
                [P(cx - 2.5, cy), P(cx - 1, cy - 3), P(cx + 1, cy), P(cx + 2.5, cy - 3)],
                fill=(255, 150, 40) if on else (90, 80, 70),
                width=max(1, int(1.2 * K)),
            )
            d.rectangle([P(cx - 3.5, cy + 7), P(cx + 3.5, cy + 11)], fill=(150, 150, 150), outline=OUTLINE, width=lw)
        elif side == 1 and prop == "candle" and act not in ("point", "wave", "cheer"):
            cx, cy = hand[0] + 2, hand[1] - 4
            flick = 0.85 + 0.15 * math.sin(t * 23) * math.sin(t * 7)
            if not pose.get("candle_out"):
                for rr, al in ((16, 30), (10, 50)):
                    _ell(self._fxd, *P(cx, cy - 13), rr * K * flick, rr * K * flick, (255, 200, 90, al))
            d.rectangle([P(cx - 2.5, cy - 9), P(cx + 2.5, cy + 2)], fill=(246, 240, 220), outline=OUTLINE, width=lw)
            _ell(d, *P(cx, cy + 3), 6 * K, 2 * K, (170, 140, 90), OUTLINE, lw)
            if not pose.get("candle_out"):
                d.polygon([P(cx, cy - 18 * flick), P(cx - 2.4, cy - 11), P(cx + 2.4, cy - 11)], fill=(255, 190, 60), outline=(220, 120, 30))
            else:
                for k_ in range(3):
                    _ell(
                        d,
                        *P(cx + k_ * 1.5, cy - 13 - k_ * 4 - (t * 6) % 4),
                        (1.6 + k_ * 0.6) * K,
                        (1.6 + k_ * 0.6) * K,
                        (150, 150, 150, 150),
                    )
        elif side == 1 and prop == "phone" and act not in ("point", "wave", "cheer"):
            cx, cy = hand[0] + 1, hand[1] - 6
            d.rounded_rectangle([P(cx - 3.5, cy - 6), P(cx + 3.5, cy + 6)], radius=int(1 * K), fill=(30, 30, 40), outline=OUTLINE, width=lw)
            d.rectangle([P(cx - 2.5, cy - 5), P(cx + 2.5, cy + 4.5)], fill=(150, 210, 255))
        if side == 1 and act not in ("point", "wave"):
            if prop == "lance_shield":
                _ell(d, *P(hand[0] + 3, hand[1] - 4), 14 * K, 14 * K, (176, 132, 82), OUTLINE, lw)
                _ell(d, *P(hand[0] + 3, hand[1] - 4), 10.5 * K, 10.5 * K, None, (120, 84, 50), max(1, int(1.4 * K)))
                _ell(d, *P(hand[0] + 3, hand[1] - 4), 3.4 * K, 3.4 * K, (214, 186, 120), OUTLINE, lw)
            elif prop == "scroll":
                d.rounded_rectangle(
                    [P(hand[0] - 2, hand[1] - 10), P(hand[0] + 4, hand[1] + 6)],
                    radius=int(2 * K),
                    fill=(240, 226, 190),
                    outline=OUTLINE,
                    width=lw,
                )
            elif prop == "book":
                d.polygon(
                    [P(hand[0] - 7, hand[1] - 6), P(hand[0] + 8, hand[1] - 8), P(hand[0] + 9, hand[1] + 4), P(hand[0] - 6, hand[1] + 6)],
                    fill=(130, 48, 40),
                    outline=OUTLINE,
                    width=lw,
                )
                d.line([P(hand[0] - 5, hand[1] - 4), P(hand[0] + 7, hand[1] - 6)], fill=(214, 170, 72), width=max(1, int(K)))
            elif prop == "basket":
                d.chord([P(hand[0] - 8, hand[1] - 6), P(hand[0] + 8, hand[1] + 8)], 0, 180, fill=(176, 130, 70), outline=OUTLINE, width=lw)

    # ---------------------------------------------------------------- sticker finishing
    def _draw_pack(self, pose):
        self._fx = None
        act = pose.get("action", "idle")
        src = self.pack.get(act) or self.pack.get("idle")
        ss = 2
        h = int(self.height_px * ss)
        k = h / src.height
        art = src.resize((max(1, int(src.width * k)), h), Image.Resampling.LANCZOS)
        t = pose.get("t", 0.0)
        bob = int((abs(math.sin(t * 2 * math.pi * 1.7)) * -0.02 if act == "walk" else math.sin(t * 2.2) * 0.004) * h)
        pad = int(h * 0.1)
        img = Image.new("RGBA", (art.width + 2 * pad, art.height + 2 * pad), (0, 0, 0, 0))
        img.alpha_composite(art, (pad, pad + bob))
        return img, (img.width / 2 / ss, (pad + art.height) / ss), ss

    def render(self, pose):
        if self.pack:
            img, (ax, ay), ss = self._draw_pack(pose)
        else:
            img, (ax, ay), ss = self._draw(pose)
        a = img.getchannel("A")
        r = max(3, int(self.height_px * ss * 0.028))
        grown = a.filter(ImageFilter.GaussianBlur(r * 0.55)).point(lambda v: 255 if v > 18 else 0).filter(ImageFilter.GaussianBlur(1.2))
        shadow = grown.filter(ImageFilter.GaussianBlur(r * 0.9)).point(lambda v: int(v * 0.42))
        out = Image.new("RGBA", img.size, (0, 0, 0, 0))
        off = int(r * 0.7)
        out.paste(Image.new("RGBA", img.size, (40, 26, 16, 255)), (off, off), shadow)
        out.paste(Image.new("RGBA", img.size, (255, 253, 247, 255)), (0, 0), grown)
        out.alpha_composite(img)
        fx = getattr(self, "_fx", None)
        if fx is not None and fx.getbbox():
            out.alpha_composite(fx.filter(ImageFilter.GaussianBlur(4)))
            out.alpha_composite(img)  # keep the drawing crisp on top of its glow
        if pose.get("facing", 1) < 0:
            out = ImageOps.mirror(out)
            ax = out.width / ss - ax
        small = out.reduce(ss)
        return small, (ax, ay)


def ground_shadow(w, h):
    img = Image.new("RGBA", (int(w * 2), int(h * 2)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((w * 0.4, h * 0.6, w * 1.6, h * 1.4), fill=(40, 26, 16, 90))
    return img.filter(ImageFilter.GaussianBlur(h * 0.3))


def place(frame, char, pose, x, y, opacity=1.0, scale=1.0):
    """Composite a character with its feet at screen (x, y). Supports pop-in scale + fade."""
    spr, (ax, ay) = char.render(pose)
    if scale != 1.0:
        spr = spr.resize((max(1, int(spr.width * scale)), max(1, int(spr.height * scale))), Image.Resampling.BILINEAR)
        ax, ay = ax * scale, ay * scale
    if opacity < 0.999:
        spr.putalpha(spr.getchannel("A").point(lambda v: int(v * opacity)))
    px, py = int(round(x - ax)), int(round(y - ay))
    W, H = frame.size
    if px >= W or py >= H or px + spr.width <= 0 or py + spr.height <= 0:
        return
    frame.alpha_composite(spr, (max(px, 0), max(py, 0)), (max(-px, 0), max(-py, 0)))
