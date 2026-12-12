"""Command-line generator (same pipeline as the desktop app).

Examples
  python scripts/generate.py "Egypt: How the Nile Shaped a Nation"
  python scripts/generate.py "Why Chile Is So Long" --minutes 3 --format shorts
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ggt import pipeline  # noqa: E402

FMT = {"youtube": (1920, 1080), "shorts": (1080, 1920), "preview": (1280, 720)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="GeoGlobeTales Video Factory")
    ap.add_argument("topic")
    ap.add_argument("--minutes", type=float, default=5)
    ap.add_argument("--format", choices=FMT, default="youtube")
    ap.add_argument("--voice", default=None)
    ap.add_argument("--detail", choices=["50m", "10m"], default="50m")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument(
        "--narration",
        choices=["piper", "none"],
        default="piper",
        help="none = no synthetic voice; the video is timed for your own voice-over",
    )
    a = ap.parse_args()

    def cb(ev):
        if ev["type"] == "stage":
            print(f"[{ev['stage']:>9}] {ev['state']:7} {ev.get('msg', '')}", flush=True)
        elif ev["type"] == "eta":
            print("           " + ev["msg"], flush=True)
        elif ev["type"] == "error":
            print(ev["trace"], flush=True)

    try:
        rep = pipeline.run(
            a.topic,
            int(a.minutes * 60),
            FMT[a.format],
            voice=a.voice,
            detail=a.detail,
            use_llm=not a.no_llm,
            callback=cb,
            narration_mode=a.narration,
        )
    except Exception as e:
        print(f"\nFAILED: {e.__class__.__name__}: {e}", flush=True)
        sys.exit(1)
    if not rep:
        print("\nFAILED: production was cancelled or produced no video.", flush=True)
        sys.exit(2)
    problems = pipeline.validate_output(rep)
    if problems:
        print("\nFAILED output validation:\n  - " + "\n  - ".join(problems), flush=True)
        sys.exit(3)
    print("\nVIDEO:", rep["video"])
    print("RESULT: SUCCESS")
    sys.exit(0)
