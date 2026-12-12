"""narrate(): fits each Piper line into its window and updates subtitle timings (Piper stubbed)."""

import json, sys, tempfile
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ggt import story as ST, tts, config


@pytest.mark.skipif(config.ffmpeg() is None, reason="FFmpeg not installed (narrate() filters audio with FFmpeg)")
def test_narrate_fits_windows(monkeypatch):
    tmp = Path(tempfile.mkdtemp())
    monkeypatch.setattr(config, "VOICES_DIR", tmp)
    (tmp / "fr_FR-gilles-low.onnx").write_bytes(b"x")

    class Fake:
        def __init__(self, voice=None, length_scale=1.0, engine="auto"):
            self.engine = "piper-exe"

        def synth(self, text, out):
            d = len(text.split()) / 2.4  # ~2.4 words/s like a slow narrator
            tts.write_wav(out, 0.3 * np.sin(np.arange(int(d * tts.SR)) * 0.07), tts.SR)
            return d

    monkeypatch.setattr(tts, "TTS", Fake)
    st = json.loads((Path(__file__).resolve().parents[1] / "stories" / "appel_au_dela_fr.json").read_text(encoding="utf-8"))
    clips = ST.narrate(st, tmp, callback=lambda m: None)
    assert len(clips) == len(st["narration"])
    for a, b in zip(st["narration"][:-1], st["narration"][1:]):
        assert a["start"] < a["end"] <= b["start"] + 1e-6
    assert st["narration"][-1]["end"] <= st["duration"]
