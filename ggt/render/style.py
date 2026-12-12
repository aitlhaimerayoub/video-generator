"""Visual identity: dark cinematic palette and typography (original, not copied from any channel)."""
from functools import lru_cache

from PIL import ImageFont

from .. import config

OCEAN_TOP = (8, 16, 30)
OCEAN_BOTTOM = (4, 9, 18)
OCEAN = (7, 15, 28)
LAND = (30, 41, 56)
LAND_DIM = (24, 33, 46)
BORDER = (86, 104, 128)
COAST = (70, 92, 118)
GRATICULE = (22, 36, 56)
RIVER = (64, 140, 200)
LAKE = (12, 28, 50)
TEXT = (238, 241, 245)
TEXT_DIM = (160, 172, 188)
ACCENT = (246, 186, 72)        # warm gold - main highlight
ACCENT2 = (72, 196, 214)       # teal - secondary
ACCENT3 = (232, 96, 86)        # coral - tertiary / warnings
SEQ = [(72, 196, 214), (150, 126, 232), (232, 96, 86), (120, 200, 120), (236, 140, 200), (240, 150, 80), (130, 170, 250)]
CARD_BG = (10, 18, 32, 215)
SUB_BG = (0, 0, 0, 150)

FONT_TITLE = "InterDisplay-Black.otf"
FONT_HEAD = "InterDisplay-Bold.otf"
FONT_SEMI = "InterDisplay-SemiBold.otf"
FONT_LABEL = "Inter-SemiBold.otf"
FONT_BODY = "Inter-Medium.otf"
FONT_THUMB = "Anton-Regular.ttf"


# Arabic fonts: Windows ships "Dubai" (free Dubai Font licence) - used directly from C:\\Windows\\Fonts,
# never copied into the app. Extra folders can be listed in ARABIC_FONT_DIRS.
FONT_AR_TITLE = "DUBAI-BOLD.TTF"
FONT_AR_BODY = "DUBAI-MEDIUM.TTF"
FONT_AR_LIGHT = "DUBAI-REGULAR.TTF"
ARABIC_FONT_DIRS = [r"C:\Windows\Fonts", str(config.FONTS), "/home/claude/winfonts"]


def _resolve_font(name):
    import os
    for d in [str(config.FONTS)] + ARABIC_FONT_DIRS:
        for cand in (name, name.lower(), name.upper()):
            p = os.path.join(d, cand)
            if os.path.isfile(p):
                return p
    return config.font(name)


def has_arabic(txt):
    return any("\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f" or "\ufb50" <= ch <= "\ufeff" for ch in txt)


def _raqm_available():
    import os
    if os.environ.get("GGT_FORCE_BASIC_TEXT"):          # used by the tests to simulate a PC without libraqm
        return False
    try:
        from PIL import features
        return bool(features.check("raqm"))
    except Exception:  # noqa: BLE001
        return False


RAQM = _raqm_available()


def text_kwargs(txt):
    """Arabic needs complex shaping + right-to-left layout. With libraqm Pillow does it; without it the
    built-in shaper (arabic_shaper) prepares the text, so no extra arguments may be passed."""
    if has_arabic(txt) and RAQM:
        return {"direction": "rtl", "language": "ar"}
    return {}


def _install_basic_arabic():
    """Pillow without libraqm: shape Arabic in Python for every FreeType font call (draw.text, textlength,
    textbbox, wrapping...). Direction/language/features arguments are dropped instead of raising."""
    from .arabic_shaper import visual
    FT = ImageFont.FreeTypeFont
    if getattr(FT, "_ggt_basic_arabic", False):
        return

    def wrap(name):
        orig = getattr(FT, name)

        def f(self, text, *a, **k):
            for key in ("direction", "language", "features"):
                k.pop(key, None)
            if isinstance(text, str) and has_arabic(text):
                text = visual(text, getattr(self, "path", None) if isinstance(getattr(self, "path", None), str) else None)
            return orig(self, text, *a, **k)
        f.__name__ = name
        setattr(FT, name, f)
    for name in ("getmask2", "getmask", "getlength", "getbbox"):
        if hasattr(FT, name):
            wrap(name)
    FT._ggt_basic_arabic = True


if not RAQM:
    _install_basic_arabic()


@lru_cache(maxsize=256)
def font(name, size):
    try:
        if not RAQM:
            return ImageFont.truetype(_resolve_font(name), int(size), layout_engine=ImageFont.Layout.BASIC)
        return ImageFont.truetype(_resolve_font(name), int(size))
    except Exception:
        for fallback in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
            try:
                return ImageFont.truetype(fallback, int(size))
            except Exception:
                continue
        return ImageFont.load_default()


def rgba(c, a=255):
    return (c[0], c[1], c[2], int(a))


def mpl(c, a=1.0):
    return (c[0] / 255, c[1] / 255, c[2] / 255, a)
