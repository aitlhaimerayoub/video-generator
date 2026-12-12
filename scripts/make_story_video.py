"""Render a hand-authored story. Usage: python scripts/make_story_video.py stories/<file>.json [--no-voice]

Stories with "narration_engine": "piper" are narrated with a local Piper voice; --no-voice forces a voice-over-ready render."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ggt import story  # noqa: E402

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else "stories/yusuf_ibn_tashfin_ar.json"
    try:
        rep = story.run(path, callback=lambda m: print(m, flush=True), narration="none" if "--no-voice" in sys.argv else None)
    except Exception as e:
        import traceback

        traceback.print_exc()
        print(f"\nFAILED: {e}")
        sys.exit(1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if rep["validation"] != "passed":
        print("\nFAILED validation")
        sys.exit(3)
    print("\nRESULT: SUCCESS")
