"""Dependency detection with plain-English install instructions."""

import importlib
import json
import os
import platform
import subprocess
import sys
import urllib.request

from . import config

REQUIRED = "required"
RECOMMENDED = "recommended"
OPTIONAL = "optional"


def _run(cmd, timeout=20):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return (out.stdout or out.stderr or "").strip()
    except Exception as e:  # noqa
        return f"ERROR: {e}"


def check_all(online=True):
    """Return a list of dicts: name, level, ok, detail, fix."""
    res = []

    def add(name, level, ok, detail, fix=""):
        res.append({"name": name, "level": level, "ok": bool(ok), "detail": detail, "fix": "" if ok else fix})

    add(
        "Python",
        REQUIRED,
        sys.version_info >= (3, 10),
        f"{sys.version.split()[0]} ({sys.executable})",
        "Install Python 3.12 from python.org, then run setup.bat again.",
    )

    for mod, pipname in (("numpy", "numpy"), ("PIL", "pillow"), ("matplotlib", "matplotlib"), ("scipy", "scipy")):
        try:
            m = importlib.import_module(mod)
            add(f"Python package: {pipname}", REQUIRED, True, getattr(m, "__version__", "ok"))
        except Exception as e:
            add(
                f"Python package: {pipname}", REQUIRED, False, str(e), "Run setup.bat (or: .venv\\Scripts\\pip install -r requirements.txt)"
            )

    try:
        import tkinter  # noqa

        add("Tkinter (desktop window)", REQUIRED, True, f"Tk {tkinter.TkVersion}")
    except Exception as e:
        add("Tkinter (desktop window)", REQUIRED, False, str(e), "Re-install Python from python.org with 'tcl/tk and IDLE' ticked.")

    try:
        from PIL import features

        rq = features.check("raqm")
    except Exception:
        rq = False
    add(
        "Arabic text shaping (Pillow + libraqm)",
        OPTIONAL,
        True,
        "libraqm available" if rq else "libraqm not found - using the built-in Arabic shaper (joined letters, right-to-left)",
        "Needed only for Arabic videos. Install FriBiDi (e.g. from the MSYS2 or 'fribidi' Windows build) or render Arabic projects on a machine with libraqm.",
    )
    ar = any(os.path.isfile(os.path.join(r"C:\Windows\Fonts", f)) for f in ("DUBAI-BOLD.TTF", "DUBAI-MEDIUM.TTF"))
    if config.IS_WINDOWS:
        add(
            "Arabic font (Dubai, ships with Windows)",
            OPTIONAL,
            ar,
            "found" if ar else "not found",
            "Settings > Personalization > Fonts > download 'Dubai', or install any Arabic OpenType font.",
        )
    ff = config.ffmpeg()
    add(
        "FFmpeg (video encoding)",
        REQUIRED,
        ff,
        (_run([ff, "-version"]).splitlines() or ["?"])[0] if ff else "not found",
        "Run setup.bat (downloads FFmpeg into tools\\ffmpeg), or: winget install Gyan.FFmpeg",
    )

    # TTS
    piper_mod = False
    try:
        importlib.import_module("piper")
        piper_mod = True
    except Exception:
        pass
    pexe = config.piper_exe()
    voices = config.list_voices()
    add(
        "Piper TTS engine",
        RECOMMENDED,
        piper_mod or pexe,
        "python module" if piper_mod else (pexe or "not found"),
        "Run setup.bat (installs piper-tts). Without it the app uses the built-in Windows voice.",
    )
    add(
        "Piper narrator voices",
        RECOMMENDED,
        len(voices) > 0,
        ", ".join(voices) or "none in data\\voices",
        "Run setup.bat (downloads public-domain voices into data\\voices).",
    )
    from . import voices as V

    for L, nm in (("en", "English"), ("fr", "French"), ("ar", "Arabic")):
        have = [v["name"] for v in V.installed(L)]
        add(
            f"{nm} narrator voice (Studio)",
            OPTIONAL,
            have,
            ", ".join(have) or "none",
            f"In the app: Install voice... > {V.suggestions(L)[0]}  (or: .venv\\Scripts\\python.exe -m ggt.voices install {V.suggestions(L)[0]})",
        )
    if config.IS_WINDOWS:
        sapi = _run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices().Count",
            ]
        )
        add("Windows built-in voice (fallback)", OPTIONAL, sapi.strip().isdigit() and int(sapi.strip()) > 0, f"{sapi} voices")

    # Map data
    need = [
        "ne_50m_admin_0_countries",
        "ne_110m_admin_0_countries",
        "ne_50m_populated_places_simple",
        "ne_50m_rivers_lake_centerlines",
        "ne_50m_lakes",
    ]
    missing = [n for n in need if not (config.NE_DIR / f"{n}.geojson").exists()]
    add(
        "Natural Earth map data",
        REQUIRED,
        not missing,
        "all core layers present" if not missing else "missing: " + ", ".join(missing),
        "Run setup.bat (downloads public-domain Natural Earth data into data\\ne). The app also downloads it on first run.",
    )
    hi = (config.NE_DIR / "ne_10m_admin_0_countries.geojson").exists()
    add(
        "Natural Earth high-detail borders (10m)",
        OPTIONAL,
        hi,
        "present" if hi else "not present - 50m borders used",
        "Run setup.bat to download the detailed 1:10m borders.",
    )

    # Optional creative tools
    bl = config.blender()
    add(
        "Blender (optional 3D globe)",
        OPTIONAL,
        bl,
        bl or "not found - Python globe renderer is used instead",
        "Optional: winget install BlenderFoundation.Blender   (or setup.bat -WithBlender)",
    )
    ol = config.ollama_exe()
    add(
        "Ollama local writer (optional)",
        OPTIONAL,
        ol,
        ol or "not found - built-in fact-based script writer is used",
        "Optional: install Ollama (ollama.com) and run 'ollama pull llama3.2:3b' for more fluent scripts. Runs 100% locally.",
    )
    qg = any(os.path.isdir(p) for p in (r"C:\Program Files\QGIS 3.40", r"C:\Program Files\QGIS 3.34", r"C:\OSGeo4W"))
    add(
        "QGIS (optional, manual map editing)",
        OPTIONAL,
        qg,
        "found" if qg else "not needed - geodata is processed in Python",
        "Optional: install QGIS if you want to hand-edit custom map layers (export them as GeoJSON into data\\custom).",
    )

    if online:
        try:
            req = urllib.request.Request(
                "https://en.wikipedia.org/w/api.php?action=query&meta=siteinfo&format=json", headers={"User-Agent": config.USER_AGENT}
            )
            urllib.request.urlopen(req, timeout=10).read(100)
            add("Internet access to Wikipedia/Wikidata", REQUIRED, True, "reachable")
        except Exception as e:
            add(
                "Internet access to Wikipedia/Wikidata",
                REQUIRED,
                False,
                str(e),
                "Research needs internet. Check your connection or firewall.",
            )

    try:
        import ctypes  # noqa

        mem = None
        if config.IS_WINDOWS:

            class MS(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("a", ctypes.c_ulonglong),
                    ("b", ctypes.c_ulonglong),
                    ("c", ctypes.c_ulonglong),
                    ("d", ctypes.c_ulonglong),
                    ("e", ctypes.c_ulonglong),
                ]

            ms = MS()
            ms.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            mem = ms.ullTotalPhys / 2**30
        add(
            "System",
            OPTIONAL,
            True,
            f"{platform.platform()} | CPUs: {os.cpu_count()} | RAM: {mem:.1f} GB"
            if mem
            else f"{platform.platform()} | CPUs: {os.cpu_count()}",
        )
    except Exception:
        pass
    return res


def report_text(results):
    lines = ["GeoGlobeTales Video Factory - dependency check", "=" * 52]
    for r in results:
        mark = "OK  " if r["ok"] else ("MISSING" if r["level"] == REQUIRED else "--  ")
        lines.append(f"[{mark:7}] {r['name']} ({r['level']}): {r['detail']}")
        if r["fix"]:
            lines.append(f"           -> {r['fix']}")
    ok = all(r["ok"] for r in results if r["level"] == REQUIRED)
    lines.append("")
    lines.append("READY: all required components are installed." if ok else "NOT READY: fix the MISSING items above.")
    return "\n".join(lines), ok


def write_report(online=True):
    res = check_all(online=online)
    text, ok = report_text(res)
    (config.LOGS / "doctor_report.txt").write_text(text, encoding="utf-8")
    (config.LOGS / "doctor_report.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return text, ok, res
