"""Paths and default settings for GeoGlobeTales Video Factory."""

import os
import shutil
import sys
from pathlib import Path

# Repository root: src/ggt/config.py -> parents[2]. Runtime folders (data/, output/, logs/, tools/)
# live at the repository root so existing installations keep working.
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
NE_DIR = DATA / "ne"
CACHE_DIR = DATA / "cache"
VOICES_DIR = DATA / "voices"
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
MUSIC_DIR = ASSETS / "music"
SFX_DIR = ASSETS / "sfx"
TOOLS = ROOT / "tools"
OUTPUT = ROOT / "output"
LOGS = ROOT / "logs"

for _d in (NE_DIR, CACHE_DIR, VOICES_DIR, MUSIC_DIR, SFX_DIR, TOOLS, OUTPUT, LOGS):
    _d.mkdir(parents=True, exist_ok=True)

IS_WINDOWS = os.name == "nt"
FPS = 30

FORMATS = {
    "YouTube 16:9 (1920x1080)": (1920, 1080),
    "Shorts 9:16 (1080x1920)": (1080, 1920),
    "Preview 16:9 (1280x720)": (1280, 720),
}
DURATIONS = {"1 minute (test)": 60, "3 minutes": 180, "5 minutes": 300, "8 minutes": 480, "10 minutes": 600, "12 minutes": 720}
WORDS_PER_MINUTE = 150

DEFAULT_VOICE = "en_US-norman-medium"

USER_AGENT = "GeoGlobeTalesVideoFactory/1.0 (local desktop documentary tool; contact: local-user)"


def _first_existing(paths):
    for p in paths:
        if p and Path(p).is_file():
            return str(p)
    return None


def find_exe(name, extra_globs=()):
    """Locate an executable: tools/ folder first, then PATH, then known install folders."""
    exe = name + (".exe" if IS_WINDOWS else "")
    for pattern in (f"**/{exe}",):
        for hit in sorted(TOOLS.glob(pattern)):
            if hit.is_file():
                return str(hit)
    w = shutil.which(name)
    if w:
        return w
    for g in extra_globs:
        if not g:
            continue
        hits = sorted(_glob_abs(g)) if "*" in g else ([Path(g)] if Path(g).exists() else [])
        for h in reversed(hits):
            if Path(h).is_file():
                return str(h)
    return None


def _glob_abs(pattern):
    p = Path(pattern)
    anchor = Path(p.anchor)
    rel = str(p.relative_to(anchor))
    try:
        return list(anchor.glob(rel))
    except Exception:
        return []


def ffmpeg():
    return find_exe("ffmpeg")


def ffprobe():
    return find_exe("ffprobe")


def blender():
    return find_exe(
        "blender",
        extra_globs=(
            r"C:\Program Files\Blender Foundation\Blender*\blender.exe",
            "/usr/bin/blender",
        ),
    )


def piper_exe():
    return find_exe("piper")


def ollama_exe():
    return find_exe("ollama", extra_globs=(str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"),))


def list_voices():
    return sorted(p.stem for p in VOICES_DIR.glob("*.onnx"))


def font(name):
    return str(FONTS / name)


PYTHON = sys.executable
