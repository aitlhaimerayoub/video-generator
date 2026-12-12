"""Music + sound effects + mixing.

Background music and sound effects are synthesised procedurally on your PC, so they are original
works generated for each video - no third-party licence is involved and nothing can trigger a
Content ID claim. You can also drop your own licensed tracks (e.g. from the YouTube Audio Library)
into assets/music/ and the app will use them instead.
"""

import random
import subprocess

import numpy as np

from . import config
from .tts import read_wav, resample
from .util import log

SR = 44100

NOTE = {
    "C": -9,
    "C#": -8,
    "Db": -8,
    "D": -7,
    "D#": -6,
    "Eb": -6,
    "E": -5,
    "F": -4,
    "F#": -3,
    "Gb": -3,
    "G": -2,
    "G#": -1,
    "Ab": -1,
    "A": 0,
    "A#": 1,
    "Bb": 1,
    "B": 2,
}
PROGRESSIONS = [
    [("A", "m"), ("F", ""), ("C", ""), ("G", "")],
    [("D", "m"), ("Bb", ""), ("F", ""), ("C", "")],
    [("E", "m"), ("C", ""), ("G", ""), ("D", "")],
    [("C", "m"), ("Ab", ""), ("Eb", ""), ("Bb", "")],
    [("F#", "m"), ("D", ""), ("A", ""), ("E", "")],
]


def freq(name, octave):
    return 440.0 * 2 ** ((NOTE[name] + 12 * (octave - 4)) / 12)


def chord_freqs(root, kind, octave=3):
    third = 3 if kind == "m" else 4
    f0 = freq(root, octave)
    return [f0, f0 * 2 ** (third / 12), f0 * 2 ** (7 / 12), f0 * 2, f0 * 2 ** ((12 + third) / 12)]


def moving_average(x, win):
    """Centred moving average, same length as x (like np.convolve(x, ones(win)/win, "same")) but O(n).

    np.convolve is O(n * win): on a 5-minute mix (13.5 M samples x 11-17 k taps) it took minutes to hours
    and made the 'Music & SFX' stage look frozen."""
    x = np.asarray(x, np.float64)
    win = max(1, int(win))
    c = np.concatenate([[0.0], np.cumsum(x)])
    n = len(x)
    lo2 = np.arange(n) - win // 2  # same alignment as numpy's mode="same"
    lo = np.clip(lo2, 0, n)
    hi = np.clip(lo2 + win, 0, n)
    return ((c[hi] - c[lo]) / win).astype(np.float32)


def _lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    # one-pole IIR via cumulative trick in blocks (vectorised approximation using lfilter if scipy present)
    try:
        from scipy.signal import lfilter

        return lfilter([1 - a], [1, -a], x).astype(np.float32)
    except Exception:
        # no scipy: one-pole IIR == convolution with (1-a)*a^k; truncate when a^k < 1e-6 (FFT, fast)
        L = int(np.ceil(np.log(1e-6) / np.log(a))) if 0 < a < 1 else 1
        ir = ((1 - a) * a ** np.arange(L)).astype(np.float32)
        return _fft_convolve(np.asarray(x, np.float32), ir)


def _fft_convolve(x, ir, block=1 << 17):
    n = len(ir)
    nfft = 1 << int(np.ceil(np.log2(block + n - 1)))
    IR = np.fft.rfft(ir, nfft)
    out = np.zeros(len(x) + n - 1, np.float32)
    for s in range(0, len(x), block):
        seg = x[s : s + block]
        y = np.fft.irfft(np.fft.rfft(seg, nfft) * IR, nfft)[: len(seg) + n - 1]
        out[s : s + len(y)] += y.astype(np.float32)
    return out[: len(x)]


def _reverb_ir(seconds=2.8, seed=1):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n).astype(np.float32) * np.exp(-t * 3.2).astype(np.float32)
    ir = _lowpass(ir, 3500)
    ir[: int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))
    return ir / np.sqrt(np.sum(ir**2))


HIJAZ = [("D", ""), ("C", "m"), ("G", "m"), ("D", "")]
HIJAZ_SCALE = [("D", 4), ("D#", 4), ("F#", 4), ("G", 4), ("A", 4), ("A#", 4), ("C", 5), ("D", 5)]


def _drums(n, bpm, ranges, seed=0):
    """Soft frame-drum (bendir-like) pulse inside the given (start, end) second ranges."""
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    hit_len = int(0.5 * SR)
    th = np.arange(hit_len) / SR
    low = (np.sin(2 * np.pi * (70 + 40 * np.exp(-th * 30)) * th) * np.exp(-th * 9)).astype(np.float32)
    slap = (_lowpass(rng.standard_normal(hit_len).astype(np.float32), 2500) * np.exp(-th * 40)).astype(np.float32)
    pattern = [(0.0, 1.0, "low"), (1.0, 0.45, "slap"), (1.5, 0.35, "slap"), (2.0, 0.8, "low"), (3.0, 0.45, "slap")]
    for a, b in ranges:
        t = a
        while t < b:
            for off, g, kind in pattern:
                st = int((t + off * beat) * SR)
                if st + hit_len < n and t + off * beat < b:
                    fade = min(1.0, (t - a) / 2.0 + 0.2, (b - t) / 2.0 + 0.2)
                    out[st : st + hit_len] += (low if kind == "low" else slap) * g * 0.22 * fade
            t += 4 * beat
    return out


def generate_music(duration, seed=0, mood=None, drum_ranges=()):
    """Original ambient documentary bed: warm pads, sub bass, soft plucked arpeggio, long reverb.

    mood="hijaz": Andalusi/Maghrebi colour (Hijaz mode on D) for historical Arabic topics."""
    rng = random.Random(seed)
    hijaz = mood == "hijaz"
    prog = HIJAZ if hijaz else PROGRESSIONS[mood if isinstance(mood, int) else rng.randrange(len(PROGRESSIONS))]
    bpm = 72 if hijaz else rng.choice([72, 76, 80])
    beat = 60 / bpm
    bar = beat * 4
    chord_len = bar * 2
    n = int((duration + 4) * SR)
    t_all = np.arange(n, dtype=np.float32) / SR
    pad = np.zeros(n, np.float32)
    bass = np.zeros(n, np.float32)
    arp = np.zeros(n, np.float32)
    nch = int(np.ceil(duration / chord_len)) + 1
    for ci in range(nch):
        root, kind = prog[ci % len(prog)]
        fs = chord_freqs(root, kind, 3)
        s0 = int(ci * chord_len * SR)
        L = int(chord_len * SR * 1.25)
        s1 = min(n, s0 + L)
        if s0 >= n:
            break
        tt = np.arange(s1 - s0, dtype=np.float32) / SR
        env = np.minimum(1, tt / 1.6) * np.minimum(1, np.maximum(0, (L / SR - tt) / 2.0))
        seg = np.zeros(s1 - s0, np.float32)
        for k, f in enumerate(fs[:4]):
            for det in (-0.12, 0.0, 0.11):
                ph = rng.random() * 6.28
                ff = f * 2 ** (det / 12)
                # soft saw-like tone from 4 harmonics
                seg += sum(np.sin(2 * np.pi * ff * h * tt + ph * h) / h for h in (1, 2, 3, 4)).astype(np.float32) * (0.9 if k == 0 else 0.6)
        pad[s0:s1] += seg * env * 0.05
        bf = freq(root, 2)
        bass[s0:s1] += (np.sin(2 * np.pi * bf * tt) * env * 0.16).astype(np.float32)
        # arpeggio (eighth notes, sparse, only after the intro)
        if ci >= 1:
            notes = [fs[0] * 2, fs[2] * 2, fs[1] * 2, fs[3] * 2, fs[2] * 2, fs[4] * 2, fs[1] * 2, fs[2] * 2]
            if hijaz:
                sc = [freq(nm, o) for nm, o in HIJAZ_SCALE]
                notes = [sc[i] for i in (0, 2, 3, 4, 5, 4, 2, 1)]
            for j in range(int(chord_len / (beat / 2))):
                if rng.random() < 0.35:
                    continue
                st = s0 + int(j * beat / 2 * SR)
                ln = int(1.4 * SR)
                if st + ln >= n:
                    continue
                tn = np.arange(ln, dtype=np.float32) / SR
                f = notes[j % len(notes)]
                tone = (np.sin(2 * np.pi * f * tn) + 0.3 * np.sin(4 * np.pi * f * tn)) * np.exp(-tn * 4.5) * np.minimum(1, tn / 0.004)
                arp[st : st + ln] += tone.astype(np.float32) * 0.035
    pad = _lowpass(pad, 1400)
    if hijaz:  # constant low drone on D gives the modal colour
        bass += (np.sin(2 * np.pi * freq("D", 2) * t_all) * 0.07 + np.sin(2 * np.pi * freq("A", 2) * t_all) * 0.035).astype(np.float32)
    mix = pad + bass + arp
    if drum_ranges:
        mix = mix + _drums(n, bpm, drum_ranges, seed)
    # slow swell so the bed breathes
    mix *= (0.85 + 0.15 * np.sin(2 * np.pi * t_all / (chord_len * 4))).astype(np.float32)
    wet = _fft_convolve(mix, _reverb_ir(3.2, seed))
    out = 0.55 * mix + 0.65 * wet
    out[: int(3 * SR)] *= np.linspace(0, 1, int(3 * SR)) ** 2
    fade = int(4 * SR)
    out = out[: int(duration * SR)]
    out[-fade:] *= np.linspace(1, 0, fade)
    out /= np.max(np.abs(out)) + 1e-9
    # stereo: slight delay-based widening
    d = int(0.013 * SR)
    left = out
    right = np.concatenate([np.zeros(d, np.float32), out[:-d]])
    return np.stack([left, right], axis=1).astype(np.float32)


def load_user_music(duration):
    files = (
        sorted([p for p in config.MUSIC_DIR.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a", ".flac")])
        if config.MUSIC_DIR.exists()
        else []
    )
    if not files:
        return None, None
    f = random.choice(files)
    tmp = config.CACHE_DIR / "user_music.wav"
    subprocess.run(
        [config.ffmpeg(), "-y", "-loglevel", "error", "-i", str(f), "-ac", "2", "-ar", str(SR), str(tmp)],
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    import wave

    with wave.open(str(tmp), "rb") as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32).reshape(-1, 2) / 32767
    n = int(duration * SR)
    if len(a) < n:  # loop with 3 s crossfade
        xf = int(3 * SR)
        out = a.copy()
        while len(out) < n:
            ramp = np.linspace(0, 1, xf)[:, None]
            out[-xf:] = out[-xf:] * (1 - ramp) + a[:xf] * ramp
            out = np.concatenate([out, a[xf:]])
        a = out
    a = a[:n]
    fade = int(4 * SR)
    a[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return a / (np.max(np.abs(a)) + 1e-9), f.name


# ------------------------------------------------------------------ sound effects (synthesised)
def sfx_whoosh(length=1.1, seed=0):
    rng = np.random.default_rng(seed)
    n = int(length * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n).astype(np.float32)
    env = np.sin(np.pi * np.clip(t / length, 0, 1)) ** 2.2
    # sweep a band-pass by mixing two lowpasses with moving cutoff (cheap approximation)
    lo = _lowpass(noise, 600)
    hi = _lowpass(noise, 3500)
    sweep = (t / length).astype(np.float32)
    x = lo * (1 - sweep) + (hi - lo * 0.6) * sweep
    return (x * env * 0.5).astype(np.float32)


def sfx_tick():
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 1320 * t) * np.exp(-t * 55) + 0.5 * np.sin(2 * np.pi * 2640 * t) * np.exp(-t * 80)
    return (x * 0.35).astype(np.float32)


def sfx_hit():
    n = int(2.2 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(5)
    body = np.sin(2 * np.pi * (55 + 40 * np.exp(-t * 8)) * t) * np.exp(-t * 2.2)
    air = _lowpass(rng.standard_normal(n).astype(np.float32), 1800) * np.exp(-t * 6) * 0.6
    return ((body + air) * 0.6).astype(np.float32)


def sfx_riser(length=2.5):
    n = int(length * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(9)
    noise = _lowpass(rng.standard_normal(n).astype(np.float32), 2500)
    tone = np.sin(2 * np.pi * (200 + 500 * (t / length) ** 2) * t) * 0.25
    env = (t / length) ** 2.5
    return ((noise * 0.5 + tone) * env * 0.45).astype(np.float32)


# ------------------------------------------------------------------ mix
def mix(voice_clips, sfx_events, total_dur, out_wav, seed=0, music_gain_db=-17.0, duck_db=-11.0):
    """voice_clips: [(start_s, wav_path)]; sfx_events: [(start_s, kind)]. Writes a stereo 44.1 kHz wav."""
    n = int(total_dur * SR) + SR
    voice = np.zeros(n, np.float32)
    for st, path in voice_clips:
        a, sr = read_wav(path)
        a = resample(a, sr, SR)
        s = int(st * SR)
        e = min(n, s + len(a))
        voice[s:e] += a[: e - s]
    pk = np.max(np.abs(voice)) + 1e-9
    voice = voice / pk * 0.89
    music, music_name = load_user_music(total_dur + 1)
    if music is None:
        log.info("Audio: generating original music bed (%.0f s)", total_dur)
        music = generate_music(total_dur + 1, seed=seed)
        music_name = "original procedural score (generated by this app)"
    music = np.pad(music, ((0, max(0, n - len(music))), (0, 0)))[:n]
    # ducking envelope from voice activity
    log.info("Audio: building voice-ducking envelope (%.0f s)", total_dur)
    act = np.abs(voice)
    env = moving_average(act, int(0.25 * SR))
    env = np.clip(env / 0.03, 0, 1)
    env = moving_average(env, int(0.4 * SR))
    g_music = 10 ** (music_gain_db / 20) * 10 ** ((duck_db * env) / 20)
    out = np.zeros((n, 2), np.float32)
    out += music * g_music[:, None].astype(np.float32)
    out += voice[:, None]
    fx = {"whoosh": sfx_whoosh(), "tick": sfx_tick(), "hit": sfx_hit(), "riser": sfx_riser()}
    gains = {"whoosh": 0.22, "tick": 0.10, "hit": 0.35, "riser": 0.22}
    for st, kind in sfx_events:
        x = fx.get(kind)
        if x is None:
            continue
        s = int(st * SR)
        if s < 0 or s >= n:
            continue
        e = min(n, s + len(x))
        out[s:e] += (x[: e - s] * gains[kind])[:, None]
    out = out[: int(total_dur * SR)]
    peak = np.max(np.abs(out)) + 1e-9
    if peak > 0.98:
        out *= 0.98 / peak
    import wave

    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())
    log.info("Audio mixed: %.1fs, music: %s", total_dur, music_name)
    return music_name


# ------------------------------------------------------------------ comedic SFX (meme editing) - synthesised, original
def _env(n, a=0.004, d=8.0):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t * d)


def sfx_boing(length=0.7):
    n = int(length * SR)
    t = np.arange(n) / SR
    f = 180 + 120 * np.sin(2 * np.pi * 9 * t) * np.exp(-t * 3) + 60 * t
    ph = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(ph) * _env(n, 0.003, 4.5) * 0.6).astype(np.float32)


def sfx_slide(up=False, length=0.65):
    n = int(length * SR)
    t = np.arange(n) / SR
    k = t / length
    f = (500 + 1100 * k) if up else (1500 - 1150 * k**0.8)
    f = f * (1 + 0.025 * np.sin(2 * np.pi * 7 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    env = np.minimum(1, t / 0.03) * np.minimum(1, (length - t) / 0.08)
    return ((np.sin(ph) + 0.15 * np.sin(2 * ph)) * env * 0.4).astype(np.float32)


def sfx_pop():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(11)
    crack = rng.standard_normal(n).astype(np.float32) * np.exp(-t * 60)
    tink = np.sin(2 * np.pi * 2900 * t) * np.exp(-t * 25) * 0.4 + np.sin(2 * np.pi * 4100 * t) * np.exp(-t * 35) * 0.25
    thump = np.sin(2 * np.pi * (140 * np.exp(-t * 10) + 60) * t) * np.exp(-t * 18)
    return ((crack * 0.6 + tink + thump * 0.7) * 0.6).astype(np.float32)


def sfx_poof():
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(12)
    x = _lowpass(rng.standard_normal(n).astype(np.float32), 900) * np.minimum(1, t / 0.01) * np.exp(-t * 4.5)
    body = np.sin(2 * np.pi * (90 * np.exp(-t * 6) + 40) * t) * np.exp(-t * 7)
    return ((x * 1.6 + body * 0.6) * 0.55).astype(np.float32)


def sfx_scratch():
    n = int(0.55 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(13)
    noise = rng.standard_normal(n).astype(np.float32)
    rate = 0.5 + 0.5 * np.sin(2 * np.pi * 3.2 * t)
    f = 300 + 900 * rate
    ph = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sign(np.sin(ph)) * 0.25
    band = _lowpass(noise, 3000) - _lowpass(noise, 500)
    env = np.minimum(1, t / 0.01) * np.minimum(1, (0.55 - t) / 0.05)
    return ((tone + band * 0.8 * rate) * env * 0.5).astype(np.float32)


def sfx_crickets(length=2.2):
    n = int(length * SR)
    out = np.zeros(n, np.float32)
    for k, (st, f) in enumerate([(0.05, 4300), (0.75, 4500), (1.45, 4250)]):
        for p in range(3):
            s = st + p * 0.085
            i0 = int(s * SR)
            L = int(0.05 * SR)
            if i0 + L > n:
                continue
            tt = np.arange(L) / SR
            out[i0 : i0 + L] += (np.sin(2 * np.pi * f * tt) * np.sin(np.pi * tt / 0.05) * (1 + 0.5 * np.sin(2 * np.pi * 60 * tt))).astype(
                np.float32
            )
    return out * 0.18


def sfx_boom(length=2.4):
    n = int(length * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(14)
    body = np.sin(2 * np.pi * (38 + 70 * np.exp(-t * 9)) * t) * np.exp(-t * 1.6)
    hit = _lowpass(rng.standard_normal(n).astype(np.float32), 700) * np.exp(-t * 9) * 0.9
    return (np.tanh((body * 1.3 + hit) * 1.2) * 0.7).astype(np.float32)


def sfx_ding():
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    x = sum(
        a * np.sin(2 * np.pi * 1318.5 * m * t) * np.exp(-t * d) for a, m, d in ((1, 1, 3), (0.5, 2.0, 5), (0.3, 3.0, 8), (0.25, 4.2, 11))
    )
    return (x * np.minimum(1, t / 0.002) * 0.35).astype(np.float32)


def sfx_zap():
    n = int(0.5 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(15)
    buzz = np.sign(np.sin(2 * np.pi * 120 * t)) * 0.3 + rng.standard_normal(n) * 0.35 * (rng.random(n) < 0.3)
    return (buzz * np.minimum(1, t / 0.005) * np.exp(-t * 6) * 0.5).astype(np.float32)


def sfx_sparkle():
    n = int(1.3 * SR)
    t = np.arange(n) / SR
    out = np.zeros(n, np.float32)
    for k, f in enumerate([1568, 1976, 2349, 3136, 3951]):
        i0 = int(k * 0.07 * SR)
        tt = t[: n - i0]
        out[i0:] += (np.sin(2 * np.pi * f * tt) * np.exp(-tt * 6)).astype(np.float32)
    return out * 0.12


def sfx_gasp():
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(16)
    x = _lowpass(rng.standard_normal(n).astype(np.float32), 2200) - _lowpass(rng.standard_normal(n).astype(np.float32), 400) * 0.3
    env = np.sin(np.pi * np.clip(t / 0.45, 0, 1)) ** 0.6 * np.minimum(1, t / 0.02)
    tone = np.sin(2 * np.pi * (700 + 500 * t) * t) * 0.15
    return ((x * 0.7 + tone) * env * 0.5).astype(np.float32)


COMEDY_SFX = {
    "boing": sfx_boing,
    "slide_down": lambda: sfx_slide(False),
    "slide_up": lambda: sfx_slide(True),
    "pop": sfx_pop,
    "poof": sfx_poof,
    "scratch": sfx_scratch,
    "crickets": sfx_crickets,
    "boom": sfx_boom,
    "ding": sfx_ding,
    "zap": sfx_zap,
    "sparkle": sfx_sparkle,
    "gasp": sfx_gasp,
}
COMEDY_GAIN = {
    "boing": 0.45,
    "slide_down": 0.32,
    "slide_up": 0.32,
    "pop": 0.42,
    "poof": 0.45,
    "scratch": 0.4,
    "crickets": 0.5,
    "boom": 0.55,
    "ding": 0.4,
    "zap": 0.35,
    "sparkle": 0.4,
    "gasp": 0.3,
}


def generate_playful(duration, seed=0, bpm=112, stops=()):
    """Original bouncy comedy cue (major key, pizzicato + tuba-like bass + light percussion).

    stops: [(t0, t1)] - the music drops out completely (meme 'dramatic pause')."""
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    out = np.zeros(n, np.float32)
    beat = 60 / bpm
    prog = [("C", ""), ("A", "m"), ("F", ""), ("G", "")]
    scale = [freq(nm, o) for nm, o in (("C", 5), ("D", 5), ("E", 5), ("G", 5), ("A", 5), ("C", 6), ("D", 6), ("E", 6))]

    def pluck(f, L=0.32, g=1.0):
        m = int(L * SR)
        tt = np.arange(m) / SR
        x = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt) + 0.12 * np.sin(6 * np.pi * f * tt)) * np.exp(-tt * 11)
        return (x * np.minimum(1, tt / 0.003) * g).astype(np.float32)

    def tuba(f, L):
        m = int(L * SR)
        tt = np.arange(m) / SR
        x = np.tanh(2.2 * np.sin(2 * np.pi * f * tt)) * np.minimum(1, tt / 0.02) * np.exp(-tt * 3.5)
        return x.astype(np.float32)

    def add(x, t, g):
        s = int(t * SR)
        if s >= n:
            return
        e = min(n, s + len(x))
        out[s:e] += x[: e - s] * g

    kick = None
    m = int(0.3 * SR)
    tt = np.arange(m) / SR
    kick = (np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14)).astype(np.float32)
    hat = (_lowpass(rng.standard_normal(int(0.06 * SR)).astype(np.float32), 9000) * np.exp(-np.arange(int(0.06 * SR)) / SR * 70)).astype(
        np.float32
    )
    snap = (rng.standard_normal(int(0.15 * SR)).astype(np.float32) * np.exp(-np.arange(int(0.15 * SR)) / SR * 30)).astype(np.float32)
    nb = int(duration / beat) + 1
    mel = [0, 2, 4, 2, 3, 4, 5, 4, 2, 0, 1, 2, 4, 3, 2, 1]
    for b in range(nb):
        t = b * beat
        root, kind = prog[(b // 4) % 4]
        cf = chord_freqs(root, kind, 3)
        add(tuba(freq(root, 2) if b % 2 == 0 else freq(root, 2) * 1.5, beat * 0.9), t, 0.22)
        for k, f in enumerate(cf[1:4]):  # offbeat chord stabs (oom-PAH)
            add(pluck(f * 2, 0.18, 0.5), t + beat / 2, 0.12)
        add(kick, t, 0.35 if b % 2 == 0 else 0.0)
        add(snap, t, 0.0 if b % 2 == 0 else 0.10)
        add(hat, t + beat / 2, 0.08)
        if b >= 4:  # melody in eighths with rests
            for h in range(2):
                if rng.random() < 0.3:
                    continue
                idx = mel[(b * 2 + h) % len(mel)] + (2 if (b // 8) % 2 else 0)
                add(pluck(scale[min(idx, len(scale) - 1)], 0.3, 1.0), t + h * beat / 2, 0.13)
    # dramatic pauses: hard stop with 20 ms fades
    env = np.ones(n, np.float32)
    for a, b in stops:
        i0, i1 = int(a * SR), int(b * SR)
        r = int(0.02 * SR)
        env[max(0, i0 - r) : i0] = np.minimum(env[max(0, i0 - r) : i0], np.linspace(1, 0, i0 - max(0, i0 - r)))
        env[i0:i1] = 0
        env[i1 : min(n, i1 + r)] = np.minimum(env[i1 : min(n, i1 + r)], np.linspace(0, 1, min(n, i1 + r) - i1))
    out *= env
    out /= np.max(np.abs(out)) + 1e-9
    d = int(0.011 * SR)
    right = np.concatenate([np.zeros(d, np.float32), out[:-d]])
    return np.stack([out, right * 0.95], axis=1).astype(np.float32)


# ------------------------------------------------------------------ suspense / horror (original, synthesised)
def sfx_phone_ring(length=2.0):
    """Classic dual-tone ring (440+480 Hz US-style cadence shortened) with a little room."""
    n = int(length * SR)
    t = np.arange(n) / SR
    tone = (np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 480 * t)) * 0.5
    trem = (np.sin(2 * np.pi * 20 * t) > 0).astype(np.float32) * 0.6 + 0.4  # bell-like warble
    gate = ((t % 1.0) < 0.75).astype(np.float32)
    env = np.minimum(1, t / 0.01) * np.minimum(1, (length - t) / 0.05)
    x = tone * trem * gate * env
    return _fft_convolve(x.astype(np.float32), _reverb_ir(0.6, 3) * 0.3) + x * 0.8


def sfx_vibrate(length=1.6):
    n = int(length * SR)
    t = np.arange(n) / SR
    buzz = np.sign(np.sin(2 * np.pi * 150 * t)) * 0.5 + np.sin(2 * np.pi * 300 * t) * 0.3
    gate = ((t % 0.8) < 0.45).astype(np.float32)
    return (_lowpass((buzz * gate).astype(np.float32), 1800) * 0.9).astype(np.float32)


def sfx_knock():
    """Single heavy knock on a wooden door."""
    n = int(0.5 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(21)
    body = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for a, f, d in ((1, 95, 18), (0.6, 180, 26), (0.35, 310, 35), (0.2, 520, 45)))
    click = _lowpass(rng.standard_normal(n).astype(np.float32), 2500) * np.exp(-t * 90) * 0.8
    return (np.tanh((body + click) * 1.5) * 0.8).astype(np.float32)


def sfx_breath(length=1.4, seed=0):
    n = int(length * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(30 + seed)
    noise = rng.standard_normal(n).astype(np.float32)
    band = _lowpass(noise, 1600) - _lowpass(noise, 250)
    env = np.sin(np.pi * np.clip(t / (length * 0.45), 0, 1)) ** 1.5 * (t < length * 0.45) + 0.8 * np.sin(
        np.pi * np.clip((t - length * 0.5) / (length * 0.45), 0, 1)
    ) ** 1.5 * (t >= length * 0.5)
    return (band * env * 1.6).astype(np.float32)


def sfx_heartbeat(length=1.0):
    n = int(length * SR)
    t = np.arange(n) / SR
    out = np.zeros(n, np.float32)
    for st, g in ((0.0, 1.0), (0.22, 0.7)):
        tt = t - st
        m = tt >= 0
        out[m] += (np.sin(2 * np.pi * 52 * tt[m]) * np.exp(-tt[m] * 16) * g).astype(np.float32)
    return out * 0.9


def sfx_thunder(length=4.0, seed=0):
    n = int(length * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(40 + seed)
    x = _lowpass(_lowpass(rng.standard_normal(n).astype(np.float32), 300), 180) * 6
    env = np.minimum(1, t / 0.05) * np.exp(-t * 0.9) * (1 + 0.6 * np.sin(2 * np.pi * 1.3 * t) ** 2)
    crack = _lowpass(rng.standard_normal(n).astype(np.float32), 4000) * np.exp(-t * 12) * 0.5
    return np.tanh((x * env + crack) * 1.2).astype(np.float32) * 0.8


def sfx_static(length=0.6, seed=0):
    n = int(length * SR)
    rng = np.random.default_rng(50 + seed)
    x = _lowpass(rng.standard_normal(n).astype(np.float32), 6000) - _lowpass(rng.standard_normal(n).astype(np.float32), 800)
    crackle = (rng.random(n) < 0.004) * rng.standard_normal(n) * 3
    t = np.arange(n) / SR
    return ((x * 0.4 + crackle) * np.minimum(1, t / 0.02) * np.minimum(1, (length - t) / 0.05)).astype(np.float32) * 0.5


def sfx_impact(length=3.0):
    """Cinematic low 'braam' hit."""
    n = int(length * SR)
    t = np.arange(n) / SR
    x = sum(np.tanh(3 * np.sin(2 * np.pi * f * t)) * g for f, g in ((41.2, 1.0), (61.7, 0.5), (82.4, 0.35)))
    rng = np.random.default_rng(60)
    hit = _lowpass(rng.standard_normal(n).astype(np.float32), 900) * np.exp(-t * 10)
    env = np.minimum(1, t / 0.02) * np.exp(-t * 0.9)
    return ((x * env * 0.5 + hit * 0.7) * 0.8).astype(np.float32)


HORROR_SFX = {
    "phone_ring": sfx_phone_ring,
    "vibrate": sfx_vibrate,
    "knock": sfx_knock,
    "breath": sfx_breath,
    "heartbeat": sfx_heartbeat,
    "thunder": sfx_thunder,
    "static": sfx_static,
    "impact": sfx_impact,
}
HORROR_GAIN = {
    "phone_ring": 0.32,
    "vibrate": 0.35,
    "knock": 0.75,
    "breath": 0.32,
    "heartbeat": 0.7,
    "thunder": 0.55,
    "static": 0.25,
    "impact": 0.6,
}


def rain_bed(duration, seed=0, intensity_keys=((0, 1.0),)):
    """Continuous rain on windows (stereo): filtered noise + random droplets; intensity_keys [(t, gain)]."""
    n = int(duration * SR)
    rng = np.random.default_rng(70 + seed)
    out = np.zeros((n, 2), np.float32)
    for ch in range(2):
        noise = rng.standard_normal(n).astype(np.float32)
        hiss = _lowpass(noise, 5000) - _lowpass(noise, 700)
        drops = np.zeros(n, np.float32)
        idx = rng.integers(0, n, int(duration * 60))
        drops[idx] = rng.uniform(0.3, 1.0, len(idx))
        drops = _fft_convolve(
            drops, (np.exp(-np.arange(int(0.01 * SR)) / SR * 500) * np.sin(np.arange(int(0.01 * SR)) * 0.9)).astype(np.float32)
        )
        out[:, ch] = hiss * 0.35 + drops * 0.25
    ts = np.array([k[0] for k in intensity_keys], float)
    gs = np.array([k[1] for k in intensity_keys], float)
    g = np.interp(np.arange(n) / SR, ts, gs).astype(np.float32)
    return out * g[:, None]


def generate_suspense(duration, seed=0, rise=(0.0, 1.0), stops=(), pulse_from=None, bpm=60):
    """Original dark suspense score: low drone in D minor, dissonant high strings that slowly rise,
    a heartbeat-like sub pulse from `pulse_from`, ticking clock texture. stops: [(t0, t1)] silence."""
    rng = np.random.default_rng(seed)
    n = int((duration + 1) * SR)
    t = np.arange(n, dtype=np.float32) / SR
    k = np.clip(t / max(1e-6, duration), 0, 1)
    level = rise[0] + (rise[1] - rise[0]) * k**1.6  # tension grows over the video
    drone = np.zeros(n, np.float32)
    for f, g in ((36.71, 1.0), (55.0, 0.45), (73.42, 0.4), (77.78, 0.18)):  # D1, A1, D2 + Eb2 (minor 2nd = unease)
        lfo = 1 + 0.004 * np.sin(2 * np.pi * rng.uniform(0.05, 0.12) * t + rng.uniform(0, 6))
        drone += (np.sin(2 * np.pi * f * np.cumsum(lfo) / SR) * g).astype(np.float32)
    drone = np.tanh(drone * 0.8) * 0.5
    strings = np.zeros(n, np.float32)
    for f0 in (587.3, 622.3, 880.0):  # D5, Eb5 cluster + A5, slowly bending up
        f = f0 * (1 + 0.03 * k)
        ph = 2 * np.pi * np.cumsum(f * (1 + 0.003 * np.sin(2 * np.pi * 5.2 * t))) / SR
        strings += (np.sin(ph) + 0.3 * np.sin(2 * ph)).astype(np.float32)
    strings = _lowpass(strings, 2500) * (0.02 + 0.12 * k**2)
    pulse = np.zeros(n, np.float32)
    if pulse_from is not None:
        beat = 60 / bpm
        hb = sfx_heartbeat()
        tt = pulse_from
        while tt < duration:
            sp = beat * (1 - 0.35 * np.clip((tt - pulse_from) / max(1, duration - pulse_from), 0, 1))  # speeds up
            s = int(tt * SR)
            e = min(n, s + len(hb))
            pulse[s:e] += hb[: e - s] * 0.5
            tt += sp
    tick = np.zeros(n, np.float32)
    clk = sfx_tick() if "sfx_tick" in globals() else None
    if clk is not None:
        for b in np.arange(0, duration, 1.0):
            s = int(b * SR)
            e = min(n, s + len(clk))
            tick[s:e] += clk[: e - s] * 0.12
    mono = (drone * (0.55 + 0.45 * level) + strings * level + pulse * level + tick * (0.3 + 0.7 * level)).astype(np.float32)
    wet = _fft_convolve(mono, _reverb_ir(3.5, seed + 2))
    out = mono * 0.75 + wet * 0.5
    env = np.ones(n, np.float32)
    r = int(0.03 * SR)
    for a, b in stops:
        i0, i1 = int(a * SR), int(b * SR)
        env[max(0, i0 - r) : i0] = np.minimum(env[max(0, i0 - r) : i0], np.linspace(1, 0, i0 - max(0, i0 - r)))
        env[i0:i1] = 0
        env[i1 : min(n, i1 + r)] = np.minimum(env[i1 : min(n, i1 + r)], np.linspace(0, 1, min(n, i1 + r) - i1))
    out *= env
    out /= np.max(np.abs(out)) + 1e-9
    d = int(0.013 * SR)
    right = np.concatenate([np.zeros(d, np.float32), out[:-d]])
    return np.stack([out, right], axis=1)[: int((duration + 1) * SR)].astype(np.float32)
