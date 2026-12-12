"""Live Studio test matrix (needs internet: Wikipedia / Wikidata / Wikimedia Commons). Run on the PC:
    scripts/windows/run_studio_tests.bat            (quick: 4 Shorts + failure cases, ~25-40 min)
    scripts/windows/run_studio_tests.bat --long     (also the 5-minute landscape documentary)
Writes logs\\studio_test_report.md. Each case reports PASS / FAIL with the exact reason.
"""

import json, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ggt import config, studio, voices

CASES = [
    (
        "Geography · EN · 60 s Shorts",
        {"topic": "Why is Chile so long and thin?", "lang": "en", "duration": 60, "format": "YouTube Shorts 9:16"},
        "video",
    ),
    (
        "History · FR · 60 s Shorts",
        {"topic": "La bataille de Poitiers en 732", "lang": "fr", "duration": 60, "format": "TikTok 9:16"},
        "video",
    ),
    ("Mystery · AR · 60 s Shorts", {"topic": "لغز مثلث برمودا", "lang": "ar", "duration": 60, "format": "Instagram Reels 9:16"}, "video"),
    (
        "Science · EN · 90 s",
        {"topic": "How did Apollo 11 land on the Moon?", "lang": "en", "duration": 90, "format": "YouTube Shorts 9:16"},
        "video",
    ),
    (
        "Fiction · FR · user script",
        {
            "topic": "L'appel venu de l'au-delà",
            "lang": "fr",
            "duration": 30,
            "format": "YouTube Shorts 9:16",
            "script_mode": "user",
            "fiction_ok": True,
            "user_script": "À trois heures du matin, son téléphone sonne. L'appel vient de son propre numéro. "
            "Une voix murmure : ne l'ouvre pas. Puis on frappe à la porte.",
        },
        "video",
    ),
    ("Failure · no sources", {"topic": "Zxqvbnm Qwrtplk Fhgjdks", "lang": "en", "duration": 30}, "error"),
]
LONG = [
    (
        "Documentary · EN · 5 min landscape",
        {"topic": "The Franklin expedition", "lang": "en", "duration": 300, "format": "YouTube Landscape 16:9"},
        "video",
    )
]


def main():
    cases = CASES + (LONG if "--long" in sys.argv else [])
    rows = []
    for name, opts, expect in cases:
        o = dict(opts)
        L = o.get("lang", "en")
        if not voices.choose(L):
            o["narration"] = "none"
            note = f"no {L} voice installed -> rendered without narration"
        else:
            note = f"voice {voices.choose(L)}"
        print(f"\n=== {name} ({note}) ===", flush=True)
        t = time.time()
        try:
            rep = studio.run(
                o,
                callback=lambda e: (
                    print(json.dumps(e, ensure_ascii=False)[:200], flush=True) if e["type"] in ("stage", "error", "done") else None
                ),
            )
        except Exception as e:
            rep = {"error": f"CRASH {e}: {traceback.format_exc()[-400:]}"}
        ok = (expect == "video" and rep.get("video") and not rep.get("error")) or (
            expect == "error" and rep.get("error") and "CRASH" not in rep["error"]
        )
        rows.append(
            f"| {name} | {'PASS' if ok else 'FAIL'} | {time.time() - t:.0f} s | {note} | "
            f"{(rep.get('video') or rep.get('error') or '')[:160].replace(chr(10), ' ')} | {'; '.join(rep.get('warnings', []))[:160]} |"
        )
    # missing-voice behaviour (temporarily hide voices)
    real = config.VOICES_DIR
    config.VOICES_DIR = ROOT / "tests" / "fixtures" / "no_voices"
    config.VOICES_DIR.mkdir(parents=True, exist_ok=True)
    rep = studio.run({"topic": "The Nile", "lang": "fr", "duration": 30})
    config.VOICES_DIR = real
    ok = bool(rep.get("error")) and "voice" in rep["error"].lower()
    rows.append(
        f"| Failure · missing voice | {'PASS' if ok else 'FAIL'} | - | clear message expected | {(rep.get('error') or '')[:160].replace(chr(10), ' ')} | |"
    )
    md = (
        "# Studio live test report\n\n| Case | Result | Time | Notes | Output / error | Warnings |\n|---|---|---|---|---|---|\n"
        + "\n".join(rows)
    )
    out = config.LOGS / "studio_test_report.md"
    out.write_text(md, encoding="utf-8")
    print("\n" + md + f"\n\nReport: {out}")


if __name__ == "__main__":
    main()
