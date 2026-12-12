"""Local text-to-speech: Piper (neural, offline) -> Windows SAPI -> silent timing fallback."""

import re
import subprocess
import wave
from pathlib import Path

import numpy as np

from . import config
from .util import log

SR = 22050


def _prep(text):
    t = text.replace("km²", "square kilometres").replace("%", " percent").replace("&", " and ")
    t = re.sub(r"\bc\.\s", "circa ", t)
    t = re.sub(r"(\d),(\d{3})", r"\1\2", t)  # 1,000 -> 1000 reads better in Piper
    t = re.sub(r"(\d+) BC\b", r"\1 B.C.", t)
    t = re.sub(r"(\d+) AD\b", r"A.D. \1", t)
    return t


def write_wav(path, audio, sr=SR):
    a = np.clip(audio, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        sr, n, ch, sw = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    dt = {1: np.int8, 2: np.int16, 4: np.int32}[sw]
    a = np.frombuffer(raw, dtype=dt).astype(np.float32) / float(np.iinfo(dt).max)
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a, sr


def resample(a, sr_from, sr_to):
    if sr_from == sr_to or len(a) == 0:
        return a
    n = int(len(a) * sr_to / sr_from)
    return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)


class TTS:
    def __init__(self, voice=None, length_scale=1.06, engine="auto"):
        self.voice = voice or config.DEFAULT_VOICE
        self.length_scale = length_scale
        self.engine = None
        self._piper_voice = None
        model = config.VOICES_DIR / f"{self.voice}.onnx"
        if not model.exists():
            vs = config.list_voices()
            if vs:
                self.voice = vs[0]
                model = config.VOICES_DIR / f"{self.voice}.onnx"
        self.model = model
        if engine in ("auto", "piper") and model.exists():
            try:
                from piper import PiperVoice  # piper-tts >= 1.3

                self._piper_voice = PiperVoice.load(str(model))
                self.engine = "piper-python"
            except Exception as e:
                log.info("piper python module unavailable (%s)", e)
                if config.piper_exe():
                    self.engine = "piper-exe"
        if self.engine is None and engine in ("auto", "sapi") and config.IS_WINDOWS:
            self.engine = "sapi"
        if self.engine is None:
            self.engine = "silent"
        log.info("TTS engine: %s (voice %s)", self.engine, self.voice if self.engine.startswith("piper") else "-")

    def describe(self):
        return {
            "piper-python": f"Piper neural voice ({self.voice})",
            "piper-exe": f"Piper neural voice ({self.voice})",
            "sapi": "Windows built-in voice (install Piper for better quality)",
            "silent": "NO VOICE ENGINE - silent placeholder",
        }[self.engine]

    def synth(self, text, out_wav):
        """Synthesise one sentence to out_wav; returns duration in seconds."""
        text = _prep(text)
        out_wav = Path(out_wav)
        if self.engine == "piper-python":
            audio = self._piper_python(text)
            write_wav(out_wav, audio, SR)
        elif self.engine == "piper-exe":
            # piper.exe cannot open paths with non-ASCII characters on Windows (it crashes with 0xC0000409 when the
            # project folder has an Arabic or accented name), so it always writes to a plain ASCII temp file.
            import os
            import tempfile

            tmp_dir = config.CACHE_DIR if str(config.CACHE_DIR).isascii() else Path(tempfile.gettempdir())
            import uuid

            tmp = tmp_dir / f"piper_{os.getpid()}_{uuid.uuid4().hex[:8]}.wav"
            cmd = [
                config.piper_exe(),
                "--model",
                _ascii_path(self.model),
                "--output_file",
                str(tmp),
                "--length_scale",
                str(self.length_scale),
            ]
            r = subprocess.run(
                cmd, input=text.encode("utf-8"), capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            if r.returncode != 0 or not tmp.exists():
                err = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-3:]
                raise RuntimeError(f"Piper failed (exit code {r.returncode}) for voice {self.voice}: {' | '.join(err) or 'no message'}")
            a, sr = read_wav(tmp)
            tmp.unlink(missing_ok=True)
            write_wav(out_wav, resample(a, sr, SR), SR)
        elif self.engine == "sapi":
            tmp = out_wav.with_suffix(".sapi.wav")
            ps = (
                "Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'en-*' } | Select-Object -First 1; "
                "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; $s.Rate = -1; "
                f"$s.SetOutputToWaveFile('{tmp}'); $s.Speak([Console]::In.ReadToEnd()); $s.Dispose()"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                input=text.encode("utf-8"),
                capture_output=True,
                check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            a, sr = read_wav(tmp)
            write_wav(out_wav, resample(a, sr, SR), SR)
            tmp.unlink(missing_ok=True)
        else:
            dur = max(1.2, len(text.split()) / (config.WORDS_PER_MINUTE / 60.0))
            write_wav(out_wav, np.zeros(int(dur * SR), np.float32), SR)
        a, _ = read_wav(out_wav)
        a = _trim(a)
        write_wav(out_wav, a, SR)
        return len(a) / SR

    def _piper_python(self, text):
        v = self._piper_voice
        chunks = []
        if hasattr(v, "synthesize_stream_raw"):  # piper-tts 1.2.x API
            raw = b"".join(v.synthesize_stream_raw(text, length_scale=self.length_scale))
            a = np.frombuffer(raw, np.int16).astype(np.float32) / 32767
            return resample(a, getattr(getattr(v, "config", None), "sample_rate", SR), SR)
        try:
            from piper import SynthesisConfig

            cfg = SynthesisConfig(length_scale=self.length_scale, noise_scale=0.6, noise_w_scale=0.8)
            gen = v.synthesize(text, syn_config=cfg)
        except Exception:
            gen = v.synthesize(text)
        sr = SR
        for ch in gen:
            arr = getattr(ch, "audio_float_array", None)
            if arr is None:
                arr = np.frombuffer(ch.audio_int16_bytes, np.int16).astype(np.float32) / 32767
            sr = getattr(ch, "sample_rate", sr)
            chunks.append(np.asarray(arr, np.float32))
        a = np.concatenate(chunks) if chunks else np.zeros(SR, np.float32)
        return resample(a, sr, SR)


def _ascii_path(p):
    """Short 8.3 path on Windows when a path has non-ASCII characters (piper.exe needs ASCII)."""
    p = str(p)
    if p.isascii() or not config.IS_WINDOWS:
        return p
    try:
        import ctypes

        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(p, buf, 1024):
            return buf.value
    except Exception:  # noqa: BLE001
        pass
    return p


def _trim(a, thr=0.008):
    idx = np.where(np.abs(a) > thr)[0]
    if len(idx) == 0:
        return a
    s = max(0, idx[0] - int(0.03 * SR))
    e = min(len(a), idx[-1] + int(0.08 * SR))
    return a[s:e]


def split_for_tts(text):
    from .util import split_sentences

    return [s for s in split_sentences(text) if s.strip()] or [text]


def voice_license(voice):
    card = config.VOICES_DIR / f"{voice}.MODEL_CARD.txt"
    if card.exists():
        m = re.search(r"License:\s*(.+)", card.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return m.group(1).strip()
    return "see MODEL_CARD"
