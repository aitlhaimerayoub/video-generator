"""Local narrator voices (Piper) per language: catalogue, installed-voice inspection, safe selection, install.

Rule: a voice is only ever used for its own language - never an English voice for French or Arabic.
"""

import json
import sys

from . import config
from .util import log, download_file

HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main"

# Known free Piper voices. license = licence of the training data as stated on the model card.
CATALOG = {
    "en_US-norman-medium": {"lang": "en", "gender": "male", "license": "Public domain", "credit": None},
    "en_US-john-medium": {"lang": "en", "gender": "male", "license": "Public domain", "credit": None},
    "en_GB-cori-high": {"lang": "en", "gender": "female", "license": "Public domain", "credit": None},
    "fr_FR-gilles-low": {"lang": "fr", "gender": "male", "license": "CC0 (dataset)", "credit": None},
    "fr_FR-siwis-medium": {
        "lang": "fr",
        "gender": "female",
        "license": "CC BY 4.0 (dataset)",
        "credit": "Voix : Piper fr_FR-siwis (jeu de données SIWIS, CC BY 4.0)",
    },
    "ar_JO-kareem-medium": {
        "lang": "ar",
        "gender": "male",
        "license": "unclear (model card gives no licence)",
        "credit": "الصوت: Piper ar_JO-kareem",
        "warning": True,
    },
    "ar_JO-kareem-low": {
        "lang": "ar",
        "gender": "male",
        "license": "unclear (model card gives no licence)",
        "credit": "الصوت: Piper ar_JO-kareem",
        "warning": True,
    },
}
LANG_NAMES = {"en": "English", "fr": "French", "ar": "Arabic"}


def _url(name):
    lang_region, speaker, quality = name.split("-")
    return f"{HF}/{lang_region.split('_')[0]}/{lang_region}/{speaker}/{quality}/{name}"


def voice_language(name):
    """Language of an installed voice, from its .onnx.json (fallback: the file-name prefix)."""
    cfg = config.VOICES_DIR / f"{name}.onnx.json"
    try:
        d = json.loads(cfg.read_text(encoding="utf-8"))
        code = (d.get("language") or {}).get("code") or d.get("espeak", {}).get("voice") or ""
        if code:
            return code.replace("-", "_").split("_")[0].lower()
    except Exception:  # noqa: BLE001
        pass
    return name.split("_")[0].lower()


def installed(lang=None):
    out = []
    for p in sorted(config.VOICES_DIR.glob("*.onnx")):
        if not (config.VOICES_DIR / f"{p.stem}.onnx.json").exists():
            continue
        L = voice_language(p.stem)
        if lang is None or L == lang:
            info = dict(CATALOG.get(p.stem, {"gender": "unknown", "license": "see MODEL_CARD", "credit": None}))
            info.update({"name": p.stem, "lang": L})
            out.append(info)
    return out


def choose(lang, gender="any", preferred=None):
    """Best installed voice for `lang` (never another language). Returns name or None."""
    vs = installed(lang)
    if preferred and any(v["name"] == preferred for v in vs):
        return preferred
    if gender in ("male", "female"):
        g = [v for v in vs if v["gender"] == gender]
        if g:
            vs = g
    vs.sort(key=lambda v: (v.get("warning", False), {"high": 0, "medium": 1, "low": 2}.get(v["name"].split("-")[-1], 3)))
    return vs[0]["name"] if vs else None


def suggestions(lang):
    return [n for n, v in CATALOG.items() if v["lang"] == lang]


def missing_voice_message(lang):
    names = ", ".join(suggestions(lang))
    if lang == "ar":
        return (
            "No Arabic narrator voice is installed. The only free Arabic Piper voice (ar_JO-kareem) has no clear licence, "
            "so it is not downloaded automatically. To use it anyway: Install voice... > ar_JO-kareem-medium (you will be "
            "asked to confirm). Or choose 'No narration' and record your own voice."
        )
    return (
        f"No {LANG_NAMES.get(lang, lang)} narrator voice is installed. Install one from the app (Narration > Install voice) or run:\n"
        f"  .venv\\Scripts\\python.exe -m ggt.voices install {suggestions(lang)[0] if suggestions(lang) else '<voice>'}\n"
        f"Available free voices for this language: {names}. You can also choose 'No narration' and record your own voice."
    )


def install(name, progress=None):
    if name not in CATALOG:
        raise ValueError(f"Unknown voice {name}. Known: {', '.join(CATALOG)}")
    base = _url(name)
    for suffix, dest in ((".onnx", f"{name}.onnx"), (".onnx.json", f"{name}.onnx.json")):
        download_file(base + suffix, config.VOICES_DIR / dest, progress)
    try:
        download_file(base.rsplit("/", 1)[0] + "/MODEL_CARD", config.VOICES_DIR / f"{name}.MODEL_CARD.txt")
    except Exception as e:  # noqa: BLE001
        log.info("model card not downloaded: %s", e)
    log.info("voice installed: %s", name)
    return config.VOICES_DIR / f"{name}.onnx"


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "install":
        for n in sys.argv[2:]:
            print("installed", install(n))
    else:
        for L in ("en", "fr", "ar"):
            print(L, [v["name"] for v in installed(L)], "-> choose:", choose(L))
