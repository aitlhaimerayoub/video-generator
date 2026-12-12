"""Pure-Python Arabic shaping + right-to-left reordering, used when Pillow has no libraqm.

On many Windows installs Pillow's complex-text engine (libraqm + FriBiDi) is not available, so Arabic would
be drawn as disconnected letters in the wrong order - or Pillow refuses `direction="rtl"` outright. This module
turns logical Arabic text into the visual string that a basic text engine draws correctly:
  1. contextual letter forms (isolated / initial / medial / final) from Unicode Arabic Presentation Forms-B,
     built from the Unicode database itself, plus the mandatory lam-alef ligatures;
  2. visual order: the line is reversed, while runs of digits / Latin text keep their left-to-right order and
     brackets are mirrored.
"""
import re
import unicodedata
from functools import lru_cache

_FORMS = {}          # base letter -> {"isolated": ch, "final": ch, "initial": ch, "medial": ch}
_LAMALEF = {}        # (alef, form) -> ligature
for cp in range(0xFE70, 0xFEFD):
    ch = chr(cp)
    dec = unicodedata.decomposition(ch)
    m = re.match(r"<(isolated|final|initial|medial)> ([0-9A-F ]+)$", dec)
    if not m:
        continue
    form, bases = m.group(1), [chr(int(h, 16)) for h in m.group(2).split()]
    if len(bases) == 1:
        _FORMS.setdefault(bases[0], {})[form] = ch
    elif len(bases) == 2 and bases[0] == "ل":
        _LAMALEF[(bases[1], form)] = ch
_FORMS.setdefault("ـ", {"isolated": "ـ", "final": "ـ", "initial": "ـ", "medial": "ـ"})  # tatweel
_HARAKAT = re.compile("[ً-ٰٟۖ-ۭ]")
_LTR = re.compile(r"[0-9A-Za-zÀ-ɏ٠-٩۰-۹](?:[0-9A-Za-zÀ-ɏ٠-٩۰-۹.,:/%+\-]*[0-9A-Za-zÀ-ɏ٠-٩۰-۹%])?")
_MIRROR = str.maketrans("()[]{}«»<>", ")(][}{»«><")


def _dual(c):
    return "initial" in _FORMS.get(c, {})


def _letter(c):
    return c in _FORMS


def shape(text, has=None):
    """Contextual forms, logical order. `has(codepoint)` says whether the font has a glyph; a missing
    presentation form falls back to the base letter (the font draws that in its isolated shape)."""
    has = has or (lambda cp: True)
    t = _HARAKAT.sub("", text)
    out = []
    i, n = 0, len(t)
    while i < n:
        c = t[i]
        if not _letter(c):
            out.append(c)
            i += 1
            continue
        prev = t[i - 1] if i > 0 else ""
        joins_prev = _letter(prev) and _dual(prev)
        nxt = t[i + 1] if i + 1 < n else ""
        if c == "ل" and nxt in "آأإا":
            lig = _LAMALEF.get((nxt, "final" if joins_prev else "isolated"))
            if lig and has(ord(lig)):
                out.append(lig)
                i += 2
                continue
        joins_next = _dual(c) and _letter(nxt)
        form = "medial" if joins_prev and joins_next else "final" if joins_prev else "initial" if joins_next else "isolated"
        f = _FORMS[c]
        g = f.get(form) or f.get("final" if form == "medial" else "isolated") or c
        out.append(g if has(ord(g)) else c)
        i += 1
    return "".join(out)


@lru_cache(maxsize=32)
def _cmap(path):
    try:
        from fontTools.ttLib import TTFont
        return frozenset(TTFont(path, fontNumber=0, lazy=True).getBestCmap().keys())
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=4096)
def visual(text, font_path=None):
    """Logical Arabic text -> visual string for a left-to-right (basic) text engine."""
    if not any("\u0600" <= ch <= "\u06ff" for ch in text):
        return text
    cm = _cmap(font_path) if font_path else None
    s = shape(text, (lambda cp: cp in cm) if cm else None)
    parts, pos = [], 0
    for m in _LTR.finditer(s):
        if m.start() > pos:
            parts.append(("rtl", s[pos:m.start()]))
        parts.append(("ltr", m.group(0)))
        pos = m.end()
    if pos < len(s):
        parts.append(("rtl", s[pos:]))
    vis = []
    for kind, seg in reversed(parts):
        vis.append(seg if kind == "ltr" else seg[::-1].translate(_MIRROR))
    return "".join(vis)
