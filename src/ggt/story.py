"""Story mode: render a hand-authored documentary (script + scene list) without any synthetic voice.

Used for productions where the creator records their own narration (e.g. Arabic documentaries).
The narration timeline drives the subtitles and the recording script; the audio contains only
music and sound effects, plus an empty, clearly labelled narration track to record into.
"""

import json
import re
import subprocess
from pathlib import Path

import numpy as np

from . import config
from .geo import lonlat_view
from .util import log

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _view(v):
    """[lon, lat, width_deg] -> mercator view tuple."""
    return lonlat_view(v[0], v[1], v[2])


def _fmt(t):
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:05.2f}"


PARALLEL_TYPES = ("noir", "stage")


def _worker_count(n_jobs):
    import os

    env = os.environ.get("GGT_WORKERS")
    if env and env.isdigit():
        return max(1, min(int(env), n_jobs))
    cpu = os.cpu_count() or 2
    # each worker holds a few full-HD frames and runs two FFmpeg encoders: 6 is safe on 16 GB of RAM
    return max(1, min(n_jobs, cpu - 2, 6))


def _render_job(sp, W, H, fps, p, pc):
    """Runs in a worker process: render one independent scene. Returns (error or None, preview path)."""
    try:
        from .render.scenes import SceneRenderer

        rend = SceneRenderer(None, None, W, H, fps)
        last = rend.render(sp, Path(p), None, clean_path=Path(pc))
        pv = None
        if last is not None:
            pv = str(Path(p).with_suffix(".jpg"))
            last.convert("RGB").resize((360, int(360 * H / W))).save(pv, quality=80)
        return None, pv
    except Exception as e:  # noqa: BLE001
        import traceback

        return f"{e} :: {traceback.format_exc()[-300:]}", None


def _last_frame(video, folder):
    from PIL import Image

    tmp = Path(folder) / "scenes" / "_last.png"
    try:
        subprocess.run(
            [config.ffmpeg(), "-y", "-loglevel", "error", "-sseof", "-0.1", "-i", str(video), "-frames:v", "1", "-update", "1", str(tmp)],
            check=True,
            creationflags=NOWIN,
        )
        return Image.open(tmp).convert("RGBA")
    except Exception:  # noqa: BLE001
        return None


def build_specs(story, W, H, fps):
    from .render.overlays import chunk_subtitles

    scenes = story["scenes"]
    # exact frame boundaries from the global timeline (no rounding drift)
    for sc in scenes:
        f0, f1 = int(round(sc["start"] * fps)), int(round(sc["end"] * fps))
        sc["frames"] = f1 - f0
        sc["duration"] = sc["frames"] / fps
        sc["_f0"] = f0
    total_frames = sum(sc["frames"] for sc in scenes)
    expected = int(round(story["duration"] * fps))
    if total_frames != expected:
        raise ValueError(f"scene timeline covers {total_frames} frames, expected {expected}")
    for a, b in zip(scenes[:-1], scenes[1:]):
        if abs(a["end"] - b["start"]) > 1e-6:
            raise ValueError(f"gap/overlap between scenes ending {a['end']} and starting {b['start']}")
    # global subtitle timeline from narration lines
    srt = []
    burned = []
    for ln in story["narration"]:
        for s0, s1, txt in chunk_subtitles(ln["text"], ln["start"], ln["end"], W, H, max_chars=70 if W >= H else 44):
            srt.append((round(s0, 3), round(s1, 3), txt))
            if ln.get("burn", True):  # lines already shown as big on-screen text are not burned twice
                burned.append((round(s0, 3), round(s1, 3), txt))
    specs = []
    prev_view = None
    for i, sc in enumerate(scenes):
        sp = {k: v for k, v in sc.items() if not k.startswith("_")}
        sp["id"] = i
        sp["start"] = sc["start"]
        st, en = sc["start"], sc["end"]
        sp["subs"] = [(max(0.0, a - st), min(en, b) - st, t) for a, b, t in burned if a < en and b > st]
        if sp["type"] == "map":
            to = _view(sc["view"])
            frm = _view(sc["from_view"]) if sc.get("from_view") else (prev_view or to)
            sp["cam"] = {
                "from": frm,
                "to": to,
                "move": sc.get("move", 2.0 if frm != to else 0.0),
                "drift": sc.get("drift", 0.04),
                "pan": tuple(sc.get("pan", (0.0, 0.0))),
            }
            if sc.get("cam_keys"):  # [[t, lon, lat, width_deg], ...] smooth camera path
                sp["cam"]["keys"] = [[k[0], *_view(k[1:4])] for k in sc["cam_keys"]]
                to = tuple(sp["cam"]["keys"][-1][1:])
            sp["theme"] = sc.get("theme", "historical")
            prev_view = to
        elif sp["type"] == "globe":
            g = sc["globe"]
            sp["globe"] = {"lon": g["lon"], "lat": g["lat"], "highlight": g.get("highlight", []), "zoom": g.get("zoom", 3.0)}
            sp["title_out"] = g.get("title_out", 4.5)
        specs.append(sp)
    return specs, srt


def sfx_events(story, specs):
    ev = list(story.get("sfx", []))
    for sp in specs:
        t0 = sp["start"]
        for c in sp.get("cards", []):
            if c["kind"] in ("ar_chapter", "chapter"):
                ev.append([t0 + c.get("t_in", 0.3), "hit"])
        for a in sp.get("arrows", []):
            ev.append([t0 + a.get("t0", 0), "whoosh"])
        if sp.get("cam", {}).get("move", 0) > 0.5:
            ev.append([t0 + 0.05, "whoosh"])
        for c in sp.get("cities", [])[:6]:
            ev.append([t0 + c.get("t_in", 0.5), "tick"])
    ev.sort()
    # thin out: no two whooshes closer than 1.2 s, ticks 0.25 s
    out, last = [], {}
    for t, k in ev:
        gap = {"whoosh": 1.2, "tick": 0.25, "hit": 2.0, "riser": 3}.get(k, 0.08)
        if t - last.get(k, -99) >= gap:
            out.append((t, k))
            last[k] = t
    return out


def make_audio(story, events, out_wav, duration, seed=7, voice_clips=None):
    """Music + SFX bed only (NO narration)."""
    from . import audio as au
    import wave

    music, name = au.load_user_music(duration + 1)
    if music is None and story.get("music_mood") == "suspense":
        music = au.generate_suspense(
            duration + 1,
            seed=seed,
            rise=tuple(story.get("music_rise", (0.2, 1.0))),
            stops=[tuple(r) for r in story.get("music_stops", [])],
            pulse_from=story.get("pulse_from"),
        )
        name = "original procedural suspense score generated by GeoGlobeTales Video Factory (suspense mode)"
    elif music is None and story.get("music_mood") == "playful":
        music = au.generate_playful(
            duration + 1, seed=seed, bpm=story.get("bpm", 112), stops=[tuple(r) for r in story.get("music_stops", [])]
        )
        name = "original procedural comedy score generated by GeoGlobeTales Video Factory (playful mode)"
    elif music is None:
        mood = story.get("music_mood", "hijaz")
        mood_i = {"orchestral": 1, "adventure": 2, "emotional": 0, "modern": 4}.get(mood, mood)
        music = au.generate_music(duration + 1, seed=seed, mood=mood_i, drum_ranges=[tuple(r) for r in story.get("drum_ranges", [])])
        name = f"original procedural score generated by GeoGlobeTales Video Factory ({mood} mode)"
    n = int(round(duration * au.SR))
    music = np.pad(music, ((0, max(0, n - len(music))), (0, 0)))[:n] * 10 ** (-12 / 20)
    fx = {"whoosh": au.sfx_whoosh(), "tick": au.sfx_tick(), "hit": au.sfx_hit(), "riser": au.sfx_riser()}
    gains = {"whoosh": 0.16, "tick": 0.06, "hit": 0.28, "riser": 0.2}
    for k, f in au.COMEDY_SFX.items():
        fx[k] = f()
        gains[k] = au.COMEDY_GAIN[k]
    for k, f in au.HORROR_SFX.items():
        x = f()
        fx[k] = x / (np.max(np.abs(x)) + 1e-9) * 0.9
        gains[k] = au.HORROR_GAIN[k]
    music_gain = 10 ** (story.get("music_gain_db", 0) / 20)
    music *= music_gain
    for t, k in events:
        x = fx.get(k)
        s = int(t * au.SR)
        if x is None or s >= n:
            continue
        e = min(n, s + len(x))
        music[s:e] += (x[: e - s] * gains[k])[:, None]
    if story.get("rain"):
        music += au.rain_bed(duration, seed=seed, intensity_keys=[tuple(k) for k in story["rain"]])[:n] * story.get("rain_gain", 0.18)
    fade = int(story.get("music_fade_out", 2.5) * au.SR)
    if fade > 0:
        music[-fade:] *= np.linspace(1, 0, fade)[:, None]
    pk = np.max(np.abs(music)) + 1e-9
    music *= min(1.0, 0.9 / pk)

    def write(path, arr):
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(au.SR)
            w.writeframes((np.clip(arr, -1, 1) * 32767).astype(np.int16).tobytes())

    write(out_wav, music)
    if voice_clips:
        voice = np.zeros(n, np.float32)
        for st, path in voice_clips:
            a = au_read(path)
            s0 = int(st * au.SR)
            e0 = min(n, s0 + len(a))
            voice[s0:e0] += a[: e0 - s0]
        voice *= 0.89 / (np.max(np.abs(voice)) + 1e-9)
        env = au.moving_average(np.abs(voice), int(0.25 * au.SR))
        env = au.moving_average(np.clip(env / 0.03, 0, 1), int(0.4 * au.SR))
        duck = 10 ** ((story.get("duck_db", -9.0) * env) / 20) * 10 ** (story.get("bed_under_voice_db", -4.0) / 20)
        full = music * duck[:, None] + voice[:, None]
        full *= min(1.0, 0.95 / (np.max(np.abs(full)) + 1e-9))
        write(Path(out_wav).with_name("full_mix.wav"), full)
    return name


def au_read(path):
    from . import audio as au
    from .tts import read_wav, resample

    a, sr = read_wav(path)
    return resample(a, sr, au.SR)


def _ffmpeg_audio(src, dst, filt):
    subprocess.run(
        [config.ffmpeg(), "-y", "-loglevel", "error", "-i", str(src), "-af", filt, "-ac", "1", "-ar", "44100", str(dst)],
        check=True,
        creationflags=NOWIN,
    )


def voice_filters(story):
    pitch = story.get("voice_pitch", 0.92)  # <1 = deeper; tempo kept (asetrate + atempo)
    base_f = "aresample=44100"
    if abs(pitch - 1.0) > 0.005:
        base_f += f",asetrate=44100*{pitch},aresample=44100,atempo={1 / pitch:.5f}"
    base_f += ",bass=g=4:f=110,equalizer=f=3200:t=q:w=1:g=2,acompressor=threshold=-20dB:ratio=3:attack=5:release=80"
    phone_f = "highpass=f=380,lowpass=f=3000,acrusher=bits=10:mix=0.25,volume=1.4"
    return base_f, phone_f


def synth_line(tts, story, text, fx, out_wav):
    """Synthesise + process one line; returns its duration (s)."""
    from .tts import read_wav

    base_f, phone_f = voice_filters(story)
    raw = Path(out_wav).with_name(Path(out_wav).stem + "_raw.wav")
    tts.synth(text.replace("…", "...").replace("“", '"').replace("”", '"'), raw)
    f = base_f + ("," + phone_f if fx == "phone" else "")
    _ffmpeg_audio(raw, out_wav, f)
    a, sr = read_wav(out_wav)
    return len(a) / sr


def narrate(story, folder, callback=print):
    """Local Piper narration for story mode. Each line is synthesised, processed (deeper timbre, optional
    'phone' effect), and fitted into its time window [start, end] (sped up by at most max_speedup).
    The narration timings in `story` are updated to the real speech so subtitles stay in sync.
    Returns [(start, wav_path)]."""
    from .tts import TTS, read_wav

    voice = story["voice"]
    model = config.VOICES_DIR / f"{voice}.onnx"
    if not model.exists():
        raise RuntimeError(f"Voice '{voice}' is not installed ({model}). Run the download step of the .bat first.")
    tts = TTS(voice=voice, length_scale=story.get("length_scale", 1.0), engine="piper")
    if not tts.engine.startswith("piper"):
        raise RuntimeError("Piper is not available - cannot narrate (no fallback voice for this language).")
    vdir = Path(folder) / "voice"
    vdir.mkdir(parents=True, exist_ok=True)
    base_f, phone_f = voice_filters(story)
    clips = []
    lines = story["narration"]
    cursor = 0.0  # end of the previous spoken line
    for i, ln in enumerate(lines):
        raw = vdir / f"line_{i + 1:02d}_raw.wav"
        txt = ln.get("tts", ln["text"]).replace("…", "...").replace("“", '"').replace("”", '"')
        tts.synth(txt, raw)
        proc = vdir / f"line_{i + 1:02d}.wav"
        f = base_f + ("," + phone_f if ln.get("fx") == "phone" else "") + (",aecho=0.6:0.4:60:0.18" if ln.get("fx") == "whisper" else "")
        _ffmpeg_audio(raw, proc, f)
        a, sr = read_wav(proc)
        d = len(a) / sr
        win = ln["end"] - ln["start"]
        start = max(ln["start"], cursor + 0.12)  # never overlap the previous line
        if start > ln["start"] + 0.01:
            callback(f"narration line {i + 1}: starts {start - ln['start']:.2f}s later to avoid overlap")
        nxt = lines[i + 1]["start"] if i + 1 < len(lines) else story["duration"] - 0.15
        room = max(0.5, nxt - 0.1 - start)
        if d > room:
            sp = min(story.get("max_speedup", 1.25), d / room)
            fitted = vdir / f"line_{i + 1:02d}_fit.wav"
            _ffmpeg_audio(proc, fitted, f"atempo={sp:.4f}")
            proc = fitted
            a, sr = read_wav(proc)
            d = len(a) / sr
            callback(f"narration line {i + 1}: sped up x{sp:.2f} to fit")
        if i == len(lines) - 1 and start + d > story["duration"] - 0.05:
            raise RuntimeError(f"narration does not fit in {story['duration']} s - shorten the text or raise max_speedup")
        ln["start"] = round(start, 3)
        cursor = start + d
        ln["end"] = round(min(cursor + 0.15, story["duration"] - 0.05), 3)
        clips.append((start, proc))
        callback(f"narration {i + 1}/{len(lines)}: {d:.2f}s at {start:.2f}s (window {win:.2f}s)")
    for i in range(len(lines) - 1):  # subtitles of consecutive lines must not overlap
        lines[i]["end"] = min(lines[i]["end"], lines[i + 1]["start"])
    return clips


def write_script_files(story, srt, folder, base="narration_script_AR"):
    if story.get("lang") in ("fr", "en"):
        return _write_script_fr(story, folder, base)
    lines = [
        f"# {story['title']}",
        "",
        "**نص التعليق الصوتي - للتسجيل بصوتك**",
        "",
        f"المدة الكاملة للفيديو: {story['duration']:.0f} ثانية ({_fmt(story['duration'])}). الأوقات أدناه هي مواضع بداية ونهاية كل جملة في الفيديو.",
        "اقرأ كل جملة داخل نافذتها الزمنية. السرعة المقترحة: نحو 120 كلمة في الدقيقة، بنبرة هادئة واثقة.",
        "",
        "| # | من | إلى | المدة | النص |",
        "|---|---|---|---|---|",
    ]
    txt = [story["title"], "=" * 40, "نص التعليق الصوتي مع التوقيت (دقيقة:ثانية)", ""]
    for i, ln in enumerate(story["narration"], 1):
        d = ln["end"] - ln["start"]
        lines.append(f"| {i} | {_fmt(ln['start'])} | {_fmt(ln['end'])} | {d:.1f} ث | {ln['text']} |")
        txt.append(f"[{_fmt(ln['start'])} - {_fmt(ln['end'])}]  ({d:.1f} ث)\n{ln['text']}\n")
    if story.get("sources"):
        lines += ["", "## المصادر المعتمدة للتحقق من المعلومات", ""] + [f"- {s}" for s in story["sources"]]
    if story.get("notes"):
        lines += ["", "## ملاحظات تاريخية", ""] + [f"- {s}" for s in story["notes"]]
    lines += [
        "",
        "## نصائح التسجيل",
        "",
        "- سجّل في غرفة هادئة، على بعد 15-20 سم من الميكروفون، بصيغة WAV 48 كيلوهرتز إن أمكن.",
        "- يمكنك تسجيل الجمل منفصلة ثم وضع كل جملة عند توقيتها في برنامج المونتاج (CapCut / DaVinci Resolve / Premiere).",
        "- مستوى الموسيقى في الفيديو منخفض عمدًا ليبقى صوتك واضحًا؛ المسار الموسيقي متوفر أيضًا منفصلًا (music_and_sfx.flac).",
    ]
    Path(folder, base + ".md").write_text("\n".join(lines), encoding="utf-8")
    Path(folder, base + ".txt").write_text("\n".join(txt), encoding="utf-8-sig")


def _write_script_fr(story, folder, base):
    if story.get("lang") == "en":
        hdr, total, cols, phone = (
            "Narration script with timing (minute:second)",
            "Total duration",
            "| # | Start | End | Length | Text |",
            " (voice on the phone)",
        )
    else:
        hdr, total, cols, phone = (
            "Texte de narration avec minutage (minute:seconde)",
            "Durée totale",
            "| # | Début | Fin | Durée | Texte |",
            " (voix au téléphone)",
        )
    txt = [story["title"], "=" * 40, hdr, ""]
    md = [f"# {story['title']}", "", f"{total} : {story['duration']:.0f} s ({_fmt(story['duration'])}).", "", cols, "|---|---|---|---|---|"]
    for i, ln in enumerate(story["narration"], 1):
        d = ln["end"] - ln["start"]
        tag = phone if ln.get("fx") == "phone" else ""
        txt.append(f"[{_fmt(ln['start'])} - {_fmt(ln['end'])}]  ({d:.1f} s){tag}\n{ln['text']}\n")
        md.append(f"| {i} | {_fmt(ln['start'])} | {_fmt(ln['end'])} | {d:.1f} s | {ln['text']}{tag} |")
    if story.get("notes"):
        md += ["", "## Notes", ""] + [f"- {n}" for n in story["notes"]]
    Path(folder, base + ".md").write_text("\n".join(md), encoding="utf-8")
    Path(folder, base + ".txt").write_text("\n".join(txt), encoding="utf-8-sig")


def assemble(segments, clean_segments, audio_wav, folder, base_name, duration, lufs=-24, full_wav=None, lang="ara"):
    ff = config.ffmpeg()
    folder = Path(folder)

    def concat(segs, out):
        lst = folder / (out.stem + "_list.txt")
        lst.write_text("".join(f"file '{Path(s).resolve().as_posix()}'\n" for s in segs), encoding="utf-8")
        subprocess.run(
            [ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
            check=True,
            creationflags=NOWIN,
        )
        lst.unlink()

    video_subs = folder / "_video_subs.mp4"
    video_clean = folder / f"{base_name}_clean_no_subtitles_no_audio.mp4"
    concat(segments, video_subs)
    concat(clean_segments, video_clean)
    final = folder / f"{base_name}.mp4"
    if full_wav:
        # narrated video: track 1 = voice + music + SFX (-14 LUFS, Shorts level); track 2 = music + SFX only
        subprocess.run(
            [
                ff,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(video_subs),
                "-i",
                str(full_wav),
                "-i",
                str(audio_wav),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-map",
                "2:a:0",
                "-c:v",
                "copy",
                "-filter:a:0",
                "loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000",
                "-filter:a:1",
                "loudnorm=I=-20:TP=-2:LRA=11,aresample=48000",
                "-c:a",
                "aac",
                "-b:a:0",
                "192k",
                "-b:a:1",
                "160k",
                "-metadata:s:a:0",
                "title=Narration + music + SFX",
                "-metadata:s:a:0",
                f"language={lang}",
                "-metadata:s:a:1",
                "title=Music + SFX (no voice)",
                "-metadata:s:a:1",
                f"language={lang}",
                "-disposition:a:0",
                "default",
                "-disposition:a:1",
                "0",
                "-t",
                f"{duration}",
                "-movflags",
                "+faststart",
                str(final),
            ],
            check=True,
            creationflags=NOWIN,
        )
        video_subs.unlink(missing_ok=True)
        return final, video_clean
    # track 1: music + SFX (quiet bed, -24 LUFS, leaves room for the voice-over)
    # track 2: EMPTY narration track (digital silence) - a placeholder to record/replace in an editor
    subprocess.run(
        [
            ff,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(video_subs),
            "-i",
            str(audio_wav),
            "-f",
            "lavfi",
            "-t",
            f"{duration}",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-map",
            "2:a:0",
            "-c:v",
            "copy",
            "-filter:a:0",
            f"loudnorm=I={lufs}:TP=-2:LRA=11,aresample=48000",
            "-c:a",
            "aac",
            "-b:a:0",
            "192k",
            "-b:a:1",
            "64k",
            "-metadata:s:a:0",
            "title=Music and SFX",
            "-metadata:s:a:0",
            f"language={lang}",
            "-metadata:s:a:1",
            "title=Narration (empty - record your voice-over here)",
            "-metadata:s:a:1",
            f"language={lang}",
            "-disposition:a:0",
            "default",
            "-disposition:a:1",
            "0",
            "-t",
            f"{duration}",
            "-movflags",
            "+faststart",
            str(final),
        ],
        check=True,
        creationflags=NOWIN,
    )
    video_subs.unlink(missing_ok=True)
    return final, video_clean


def validate(final, clean, srt_path, story, fps, W=1920, H=1080):
    """Checks for voice-over-ready videos (no narration required)."""
    from . import compose

    problems = []
    dur_target = story["duration"]
    for path in (final, clean):
        p = Path(path)
        if not p.exists() or p.stat().st_size < 10000:
            problems.append(f"missing or empty: {p.name}")
            continue
        out = subprocess.run(
            [
                config.ffprobe(),
                "-v",
                "error",
                "-count_frames",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=nb_read_frames,width,height,r_frame_rate,duration,codec_name",
                "-of",
                "json",
                str(p),
            ],
            capture_output=True,
            text=True,
            creationflags=NOWIN,
        )
        v = json.loads(out.stdout)["streams"][0]
        if int(v["nb_read_frames"]) != int(round(dur_target * fps)):
            problems.append(f"{p.name}: {v['nb_read_frames']} frames, expected {int(round(dur_target * fps))}")
        if (v["width"], v["height"]) != (W, H) or v["r_frame_rate"] != f"{fps}/1":
            problems.append(f"{p.name}: {v['width']}x{v['height']} @ {v['r_frame_rate']}")
        dec = subprocess.run(
            [config.ffmpeg(), "-v", "error", "-i", str(p), "-f", "null", "-"], capture_output=True, text=True, creationflags=NOWIN
        )
        if dec.returncode != 0 or dec.stderr.strip():
            problems.append(f"{p.name}: decode errors: {dec.stderr[-300:]}")
    info = compose.probe(final)
    fmt_dur = float(info.get("format", {}).get("duration", 0))
    if abs(fmt_dur - dur_target) > 0.05:
        problems.append(f"container duration {fmt_dur:.3f}s, expected {dur_target:.3f}s")
    auds = [s for s in info.get("streams", []) if s.get("codec_name") == "aac"]
    if len(auds) != 2:
        problems.append(f"expected 2 audio tracks (music, empty narration), found {len(auds)}")
    # subtitles: ordered, inside the video, and inside the planned narration windows
    text = Path(srt_path).read_text(encoding="utf-8")
    times = []
    for a, b in re.findall(r"(\d\d:\d\d:\d\d,\d{3}) --> (\d\d:\d\d:\d\d,\d{3})", text):

        def ts(x):
            h, m, s = x.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))

        times.append((ts(a), ts(b)))
    windows = [(ln["start"], ln["end"]) for ln in story["narration"]]
    for k, (a, b) in enumerate(times):
        if b <= a or (k and a < times[k - 1][1] - 0.002) or b > dur_target:
            problems.append(f"subtitle {k + 1} invalid timing {a:.2f}-{b:.2f}")
        if not any(w0 - 0.002 <= a and b <= w1 + 0.002 for w0, w1 in windows):
            problems.append(f"subtitle {k + 1} ({a:.2f}-{b:.2f}) is outside every narration window")
    joined = " ".join(t for t in re.split(r"\n\d+\n\d\d:\d\d:\d\d,\d{3} --> \d\d:\d\d:\d\d,\d{3}\n", "\n" + text) if t.strip())
    for ln in story["narration"]:
        if ln["text"].split()[0] not in joined:
            problems.append(f"narration line missing from subtitles: {ln['text'][:30]}")
    return problems, {
        "frames": int(round(dur_target * fps)),
        "container_duration": fmt_dur,
        "subtitle_lines": len(times),
        "audio_tracks": len(auds),
    }


def run(story_path, out_dir=None, W=1920, H=1080, fps=30, callback=print, narration=None, voice_clips=None, cancel=None):
    """narration: None = as the story says ("narration_engine"), "none" = force voice-over-ready (no voice)."""
    from .geo import World
    from .render.basemap import Projected
    from .render.scenes import SceneRenderer
    from .compose import write_srt

    story = story_path if isinstance(story_path, dict) else json.loads(Path(story_path).read_text(encoding="utf-8"))
    if story.get("format"):
        W, H = story["format"]
    fps = story.get("fps", fps)
    names = {"srt": "subtitles_AR.srt", "script": "narration_script_AR", **story.get("output_names", {})}
    folder = Path(out_dir or (config.OUTPUT / story["folder"]))
    (folder / "scenes").mkdir(parents=True, exist_ok=True)
    engine = "none" if narration == "none" else story.get("narration_engine", "none")
    if voice_clips:
        pass  # narration already synthesised and timed by the caller (studio)
    elif engine == "piper":
        callback(f"narrating with Piper voice {story['voice']} ...")
        voice_clips = narrate(story, folder, callback)
    specs, srt = build_specs(story, W, H, fps)
    write_srt(srt, folder / names["srt"])
    write_script_files(story, srt, folder, names["script"])
    (folder / "production_plan.json").write_text(json.dumps(specs, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    import hashlib

    # ---- plan: cache keys, reused segments, and which scenes can render in parallel
    jobs, prev_key = [], ""
    for sp in specs:
        # cache: a scene is re-rendered only if its spec (or the previous scene, for cross-fades) changed
        dep = prev_key if sp.get("fade_in") else ""
        key = hashlib.md5((json.dumps(sp, sort_keys=True, ensure_ascii=False, default=str) + dep).encode()).hexdigest()[:10]
        prev_key = key
        p = folder / "scenes" / f"scene_{sp['id']:02d}_{key}.mp4"
        pc = folder / "scenes" / f"scene_{sp['id']:02d}_{key}_clean.mp4"
        reuse = p.exists() and pc.exists()
        if not reuse:
            for old in (folder / "scenes").glob(f"scene_{sp['id']:02d}_*.mp4"):
                old.unlink()
        jobs.append(
            {"sp": sp, "p": p, "pc": pc, "reuse": reuse, "parallel": (not reuse) and sp["type"] in PARALLEL_TYPES and not sp.get("fade_in")}
        )
    done = {}
    total = len(specs)
    for j in jobs:
        if j["reuse"]:
            callback(f"scene {j['sp']['id'] + 1}/{total} unchanged - reused")
            done[j["sp"]["id"]] = True

    def check_cancel():
        if cancel is not None and cancel.is_set():
            raise RuntimeError("cancelled by user")

    def preview(img_path):
        try:
            if img_path and Path(img_path).exists():
                callback(f"preview: {img_path}")
        except Exception:  # noqa: BLE001
            pass

    # ---- 1) independent scenes: rendered at the same time on several CPU cores
    par = [j for j in jobs if j["parallel"]]
    failed = []
    workers = _worker_count(len(par))
    if par and workers > 1:
        callback(f"rendering {len(par)} scenes in parallel on {workers} CPU cores")
        from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED

        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(_render_job, j["sp"], W, H, fps, str(j["p"]), str(j["pc"])): j for j in par}
            pending = set(futs)
            try:
                while pending:
                    fin, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
                    check_cancel()
                    for f in fin:
                        j = futs[f]
                        try:
                            err, pv = f.result()
                        except Exception as e:  # noqa: BLE001 - a crashed worker counts as a failed scene
                            err, pv = f"worker crashed: {e}", None
                        if err:
                            failed.append((j, err))
                        else:
                            done[j["sp"]["id"]] = True
                            callback(f"scene {len(done)}/{total} {j['sp']['type']} done")
                            preview(pv)
            except BaseException:
                for f in pending:
                    f.cancel()
                ex.shutdown(wait=False, cancel_futures=True)
                raise
    else:
        for j in par:
            j["parallel"] = False

    # ---- 2) everything else in order (maps/globes share the loaded map data; cross-fades need the scene before)
    rend = None
    prev = None
    for j in jobs:
        sp, p, pc = j["sp"], j["p"], j["pc"]
        retry = [e for jj, e in failed if jj is j]
        if done.get(sp["id"]) and not retry:
            if any(x["sp"].get("fade_in") and x["sp"]["id"] == sp["id"] + 1 and not done.get(x["sp"]["id"]) for x in jobs):
                prev = _last_frame(pc, folder)
            continue
        if rend is None:
            world = World("50m") if any(x["sp"]["type"] in ("map", "globe") and not done.get(x["sp"]["id"]) for x in jobs) else None
            rend = SceneRenderer(world, Projected(world) if world else None, W, H, fps)
        check_cancel()
        callback(f"scene {sp['id'] + 1}/{total} {sp['type']} {sp['start']:.1f}-{sp['end']:.1f}s ({sp['frames']} frames)")

        def _prog(f, _c=cancel):
            if _c is not None and _c.is_set():
                raise RuntimeError("cancelled by user")

        try:
            if retry:
                raise RuntimeError(retry[0])
            prev = rend.render(sp, p, prev if sp.get("fade_in") else None, progress=_prog, clean_path=pc)
        except Exception as e:  # noqa: BLE001
            if "cancelled by user" in str(e) or not story.get("safe_fallback", True):
                raise
            # safe correction: re-render this scene with the simple atmospheric look (same timing + subtitles)
            log.error("scene %d failed (%s) - re-rendering with the safe fallback look", sp["id"] + 1, e)
            callback(f"WARNING scene {sp['id'] + 1} failed ({str(e)[:80]}) - replaced by a safe fallback scene")
            story.setdefault("_corrections", []).append(f"scene {sp['id'] + 1}: {str(e)[:120]} -> fallback scene")
            texts = (sp.get("noir") or {}).get("texts", [])
            sp = {k: v for k, v in sp.items() if k in ("id", "start", "frames", "duration", "subs", "sub_style", "sub_y", "end")}
            sp.update(
                {
                    "type": "noir",
                    "shot": "atmos",
                    "noir": {"palette": "mystery", "texts": texts, "handheld": 1.0, "zoom": [[0, 1.0], [8, 1.12]]},
                }
            )
            prev = rend.render(sp, p, None, progress=_prog, clean_path=pc)
        done[sp["id"]] = True
        try:
            if prev is not None:
                pv = folder / "preview.jpg"
                prev.convert("RGB").resize((360, int(360 * H / W))).save(pv, quality=82)
                preview(pv)
        except Exception:  # noqa: BLE001
            pass
    segs = [j["p"] for j in jobs]
    clean = [j["pc"] for j in jobs]
    ev = sfx_events(story, specs)
    callback("audio: mixing music and sound effects")
    music_name = make_audio(story, ev, folder / "music_and_sfx.wav", story["duration"], voice_clips=voice_clips)
    base = story.get("file_name", "documentary")
    full = folder / "full_mix.wav" if voice_clips else None
    final, video_clean = assemble(
        segs,
        clean,
        folder / "music_and_sfx.wav",
        folder,
        base,
        story["duration"],
        story.get("music_lufs", -24),
        full_wav=full,
        lang=story.get("lang3", "ara"),
    )
    if full:
        full.unlink(missing_ok=True)
    # lossless, smaller stem for editing (FLAC); the WAV is removed afterwards
    subprocess.run(
        [
            config.ffmpeg(),
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(folder / "music_and_sfx.wav"),
            "-c:a",
            "flac",
            str(folder / "music_and_sfx.flac"),
        ],
        check=True,
        creationflags=NOWIN,
    )
    (folder / "music_and_sfx.wav").unlink(missing_ok=True)
    problems, stats = validate(final, video_clean, folder / names["srt"], story, fps, W, H)
    if story.get("qc_motion", False):
        qp, qs = qc_motion_and_black(final, story["duration"])
        problems += qp
        stats.update(qs)
    report = {
        "corrections": story.get("_corrections", []),
        "video": str(final),
        "clean_video": str(video_clean),
        "music": music_name,
        "narration": f"Piper local voice {story.get('voice', '')}".strip() if voice_clips else "none (voice-over ready)",
        "validation": problems or "passed",
        **stats,
    }
    (folder / "production_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def qc_motion_and_black(video, duration, window=1.0, thr=0.35):
    """No black frames (ffmpeg blackdetect) and no static stretch: every 1-second window must contain motion."""
    problems, stats = [], {}
    r = subprocess.run(
        [config.ffmpeg(), "-v", "info", "-i", str(video), "-vf", "blackdetect=d=0.03:pix_th=0.08", "-an", "-f", "null", "-"],
        capture_output=True,
        text=True,
        creationflags=NOWIN,
    )
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)
    stats["black_segments"] = len(blacks)
    if blacks:
        problems.append(f"black frames at {blacks}")
    step = 0.2
    raw = subprocess.run(
        [config.ffmpeg(), "-v", "error", "-i", str(video), "-vf", f"fps={1 / step},scale=108:192,format=gray", "-f", "rawvideo", "-"],
        capture_output=True,
        creationflags=NOWIN,
    ).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 192, 108).astype(np.float32)
    diffs = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
    per = int(window / step)
    worst = min(diffs[i : i + per].max() for i in range(0, max(1, len(diffs) - per + 1)))
    stats["min_motion_per_second"] = round(float(worst), 3)
    if worst < thr:
        problems.append(f"a {window:.0f}-second stretch is nearly static (motion {worst:.3f})")
    return problems, stats
