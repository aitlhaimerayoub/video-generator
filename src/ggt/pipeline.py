"""End-to-end production pipeline: topic -> finished MP4 + thumbnail + SEO package."""

import datetime as dt
import hashlib
import json
import threading
import time
import traceback
from pathlib import Path

from . import config
from .util import log, slugify

STAGES = [
    ("research", "Research", 10),
    ("factcheck", "Fact-check", 3),
    ("script", "Script", 3),
    ("voice", "Voice-over", 12),
    ("plan", "Scene plan", 2),
    ("visuals", "Visual generation", 58),
    ("audio", "Music & SFX", 5),
    ("render", "Final render", 4),
    ("thumbnail", "Thumbnail", 2),
    ("seo", "SEO package", 1),
]


class Cancelled(Exception):
    pass


class Reporter:
    """Thread-safe progress reporting to the GUI (or console)."""

    def __init__(self, cb=None):
        self.cb = cb or (lambda ev: None)
        self.total = sum(w for _, _, w in STAGES)
        self.done_weight = 0
        self.cur = None

    def stage(self, key, state, msg=""):
        self.cur = key
        self.cb({"type": "stage", "stage": key, "state": state, "msg": msg})
        if state == "done":
            self.done_weight += dict((k, w) for k, _, w in STAGES)[key]
            self.overall(0)

    def msg(self, text):
        log.info(text)
        self.cb({"type": "log", "msg": text})

    def overall(self, frac_in_stage):
        w = dict((k, w) for k, _, w in STAGES).get(self.cur, 0)
        self.cb({"type": "progress", "value": min(1.0, (self.done_weight + w * frac_in_stage) / self.total)})


def _md_factcheck(sheet):
    rows = ["| Claim | Value | Sources | Status | Note |", "|---|---|---|---|---|"]
    for it in sheet.items:
        v = it["value"]
        if isinstance(v, float):
            v = f"{v:,.0f}" if v > 100 else f"{v:,.1f}"
        rows.append(f"| {it['claim']} | {v} | {', '.join(it['sources'])} | {it['status']} | {it['note']} |")
    return "\n".join(rows)


class StageError(RuntimeError):
    """A mandatory production stage failed; the video must not be reported as finished."""


def _find_rendered_scene(name, frames, proj):
    """Look for an identical, complete scene segment (same spec hash in its file name) from an earlier run,
    so a re-run after a cancel/crash does not re-render 20+ minutes of identical visuals."""
    import subprocess

    fp = config.ffprobe()
    if not fp:
        return None
    cands = sorted(
        (p for p in config.OUTPUT.glob(f"*/scenes/{name}") if p.parent.parent != proj), key=lambda p: p.stat().st_mtime, reverse=True
    )
    for c in cands[:3]:
        try:
            r = subprocess.run(
                [
                    fp,
                    "-v",
                    "error",
                    "-count_packets",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=nb_read_packets",
                    "-of",
                    "csv=p=0",
                    str(c),
                ],
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if r.returncode == 0 and int(r.stdout.strip().split(",")[0]) == frames:
                return c
        except Exception:
            continue
    return None


def _last_frame(video, proj):
    import subprocess
    from PIL import Image

    png = proj / "scenes" / "_last_frame.png"
    try:
        subprocess.run(
            [config.ffmpeg(), "-y", "-loglevel", "error", "-sseof", "-0.5", "-i", str(video), "-update", "1", str(png)],
            check=True,
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return Image.open(png).convert("RGBA")
    except Exception:
        return None


def run(
    topic,
    duration_s=300,
    fmt=(1920, 1080),
    voice=None,
    detail="50m",
    use_llm=True,
    callback=None,
    cancel_event=None,
    world_cache={},  # noqa: B006 - deliberate process-wide map cache
    allow_silent_voice=False,
    narration_mode="piper",
):
    """narration_mode: "piper" (default, synthetic voice) or "none" (voice-over ready: no TTS, timings
    planned from reading speed, music bed only, empty narration track to record into)."""
    cancel_event = cancel_event or threading.Event()
    R = Reporter(callback)
    W, H = fmt
    t_start = time.time()

    def check():
        if cancel_event.is_set():
            raise Cancelled()

    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    proj = config.OUTPUT / f"{stamp}_{slugify(topic, 50)}"
    for sub in ("voice", "scenes"):
        (proj / sub).mkdir(parents=True, exist_ok=True)
    R.cb({"type": "project", "path": str(proj)})
    R.msg(f"Project folder: {proj}")
    try:
        # ------------------------------------------------ load geodata
        from . import geo

        key = detail
        if key not in world_cache:
            R.msg("Loading map data (first time takes ~20 s)...")
            world_cache[key] = geo.World(detail)
        world = world_cache[key]
        check()

        # ------------------------------------------------ 1. research
        from . import research as rs

        R.stage("research", "running")
        res = rs.research(topic, world, status=R.msg)
        (proj / "research.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        R.stage("research", "done", f"{len(res['pages'])} articles, {len(res['sources'])} sources")
        check()

        # ------------------------------------------------ 2. fact-check
        from . import factcheck as fc

        R.stage("factcheck", "running")
        verified, sheet = fc.verify(res, world)
        (proj / "fact_check.md").write_text(f"# Fact-check report: {topic}\n\n" + _md_factcheck(sheet), encoding="utf-8")
        (proj / "verified_facts.json").write_text(json.dumps(verified, indent=1, default=str), encoding="utf-8")
        nver = sum(1 for i in sheet.items if i["status"] == "verified")
        R.stage("factcheck", "done", f"{nver} facts verified by 2+ sources")
        check()

        # ------------------------------------------------ 3. script
        from . import scriptwriter as sw

        R.stage("script", "running")
        script = sw.write_script(topic, res, verified, world, duration_s)
        model = sw.ollama_available() if use_llm else None
        if model:
            R.msg(f"Polishing wording with local model {model} (facts locked)")
            script = sw.polish_with_ollama(script, model)
        (proj / "script.json").write_text(json.dumps(script, indent=1), encoding="utf-8")
        md = [f"# {topic}\n"]
        sec = None
        for b in script["beats"]:
            if b["section"] != sec:
                sec = b["section"]
                md.append(f"\n## {sec}\n")
            md.append(
                b["text"]
                + (
                    f"  \n<sub>[source]({b['source']}) | visual: {b['visual']['type']}</sub>"
                    if b.get("source")
                    else f"  \n<sub>visual: {b['visual']['type']}</sub>"
                )
            )
        (proj / "script.md").write_text("\n".join(md), encoding="utf-8")
        words = sum(len(b["text"].split()) for b in script["beats"])
        R.stage("script", "done", f"{len(script['beats'])} beats, {words} words")
        check()

        # ------------------------------------------------ 4. voice
        from .tts import TTS, split_for_tts

        R.stage("voice", "running")
        no_voice = narration_mode == "none"
        tts = TTS(voice, engine="silent") if no_voice else TTS(voice)
        R.msg("Narration: none - timeline planned for your own voice-over" if no_voice else f"Voice engine: {tts.describe()}")
        if tts.engine == "silent" and not allow_silent_voice and not no_voice:
            raise StageError("No text-to-speech engine is available (Piper or Windows voice). Run setup.bat.")
        from .tts import read_wav
        import numpy as _np

        beat_audio = []
        nb = len(script["beats"])
        speech_total = 0.0
        for i, b in enumerate(script["beats"]):
            sents = []
            for j, s in enumerate(split_for_tts(b["text"])):
                wav = proj / "voice" / f"b{i:03d}_{j:02d}.wav"
                try:
                    d = tts.synth(s, wav)
                except Exception as e:
                    raise StageError(f"Voice synthesis failed ({tts.engine}) for: '{s[:60]}...': {e}") from e
                a, _sr = read_wav(wav)
                peak = float(_np.max(_np.abs(a))) if len(a) else 0.0
                if not no_voice and tts.engine != "silent" and (d < 0.3 or peak < 0.01):
                    raise StageError(f"Voice engine produced no audible audio for: '{s[:60]}' (duration {d:.2f}s, peak {peak:.3f})")
                speech_total += d
                sents.append((s, d, str(wav)))
            beat_audio.append(sents)
            R.overall((i + 1) / nb)
            check()
        R.stage(
            "voice", "done", ("no synthetic voice - " if no_voice else f"{tts.describe()} - ") + f"{speech_total / 60:.1f} min of narration"
        )

        # ------------------------------------------------ 5. plan
        from . import planner

        R.stage("plan", "running")
        plan = planner.plan(script, beat_audio, world, W, H)
        (proj / "production_plan.json").write_text(
            json.dumps(plan, indent=1, default=lambda o: list(o) if isinstance(o, tuple) else str(o)), encoding="utf-8"
        )
        lines = [
            f"# Production plan: {topic}",
            f"Format {W}x{H} @ {config.FPS} fps, {plan['duration']:.1f} s, {len(plan['scenes'])} scenes\n",
            "| # | Start | Dur | Type | Section | Narration |",
            "|---|---|---|---|---|---|",
        ]
        for s in plan["scenes"]:
            lines.append(
                f"| {s['id']} | {s['start']:.1f}s | {s['duration']:.1f}s | {s['type']}{' / true-size' if s.get('true_size') else ''} | {s['section']} | {s['text'][:90]} |"
            )
        (proj / "production_plan.md").write_text("\n".join(lines), encoding="utf-8")
        R.stage("plan", "done", f"{len(plan['scenes'])} scenes, {plan['duration'] / 60:.1f} min")
        check()

        # ------------------------------------------------ 6. visuals
        from .render.basemap import Projected
        from .render.scenes import SceneRenderer

        R.stage("visuals", "running")
        projd = world_cache.get(key + "_proj")
        if projd is None:
            projd = Projected(world)
            world_cache[key + "_proj"] = projd
        rend = SceneRenderer(world, projd, W, H)
        segs = []
        prev_last = None
        total_frames = sum(s["frames"] for s in plan["scenes"])
        done_frames = 0
        prev_reused = True
        t0 = time.time()
        for sc in plan["scenes"]:
            h = hashlib.md5(json.dumps(sc, sort_keys=True, default=str).encode()).hexdigest()[:10]
            out = proj / "scenes" / f"scene_{sc['id']:03d}_{h}.mp4"
            need_prev = sc.get("fade_in", 0) > 0
            R.msg(f"Rendering scene {sc['id'] + 1}/{len(plan['scenes'])} ({sc['type']}, {sc['duration']:.1f}s)")

            def prog(f, base=done_frames, n=sc["frames"]):
                R.overall((base + f * n) / total_frames)
                check()

            reused = None
            if not need_prev or prev_reused:  # a cross-fade scene is only reusable if the scene before it was too
                reused = _find_rendered_scene(out.name, sc["frames"], proj)
            if reused:
                import shutil

                shutil.copy2(reused, out)
                R.msg(f"Scene {sc['id'] + 1}/{len(plan['scenes'])} already rendered in an earlier run - reused")
                prev_last = _last_frame(out, proj)
                R.overall((done_frames + sc["frames"]) / total_frames)
                check()
            else:
                prev_last = rend.render(sc, out, prev_last if need_prev else None, progress=prog)
            prev_reused = bool(reused)
            segs.append(out)
            done_frames += sc["frames"]
            el = time.time() - t0
            eta = el / done_frames * (total_frames - done_frames)
            R.cb({"type": "eta", "msg": f"{done_frames}/{total_frames} frames, ~{eta / 60:.1f} min left"})
            if prev_last is not None:
                pv = proj / "preview.jpg"
                prev_last.convert("RGB").resize((640, int(640 * H / W))).save(pv, quality=85)
                R.cb({"type": "preview_frame", "path": str(pv)})
        R.stage("visuals", "done", f"{len(segs)} scenes rendered in {(time.time() - t0) / 60:.1f} min")
        check()

        # ------------------------------------------------ 7. audio
        from . import audio as au
        from .tts import voice_license

        R.stage("audio", "running")
        mix_wav = proj / "audio_mix.wav"
        music_desc = au.mix(
            plan["voice"], plan["sfx"], plan["duration"], mix_wav, seed=int(hashlib.md5(topic.encode()).hexdigest()[:6], 16)
        )
        R.stage("audio", "done", music_desc)

        # ------------------------------------------------ 8. compose
        from . import compose

        R.stage("render", "running")
        final = proj / f"{slugify(topic, 60)}.mp4"
        compose.concat_and_mux(segs, mix_wav, final, proj)
        compose.write_srt(plan["srt"], proj / "subtitles_en.srt")
        if no_voice:
            rows = ["# Narration script with timestamps (record your own voice-over)", ""]
            for sc in plan["scenes"]:
                for s0, s1, txt in sc["subs"]:
                    rows.append(
                        f"[{(sc['start'] + s0) // 60:02.0f}:{(sc['start'] + s0) % 60:05.2f} - {(sc['start'] + s1) // 60:02.0f}:{(sc['start'] + s1) % 60:05.2f}]  {txt}"
                    )
            (proj / "narration_script_timed.txt").write_text("\n".join(rows), encoding="utf-8")
        info = compose.probe(final)
        R.stage("render", "done", f"{final.name}")

        # ------------------------------------------------ 9. thumbnail
        from .thumbnail import make_thumbnail

        R.stage("thumbnail", "running")
        thumb = make_thumbnail(world, projd, script, topic, proj / "thumbnail.jpg")
        R.cb({"type": "thumbnail", "path": str(thumb)})
        R.stage("thumbnail", "done")

        # ------------------------------------------------ 10. SEO
        from . import seo

        R.stage("seo", "running")
        vdesc = f"{tts.describe()} - voice licence: {voice_license(tts.voice)}" if tts.engine.startswith("piper") else tts.describe()
        pack = seo.build(
            topic,
            script,
            plan,
            res,
            verified,
            world,
            vdesc,
            "original music and sound effects generated by GeoGlobeTales Video Factory" if "procedural" in music_desc else music_desc,
        )
        (proj / "youtube_seo.json").write_text(json.dumps(pack, indent=1), encoding="utf-8")
        txt = (
            ["TITLE OPTIONS"]
            + [f"  {i + 1}. {t}" for i, t in enumerate(pack["titles"])]
            + ["", "DESCRIPTION", pack["description"], "", "TAGS", ", ".join(pack["tags"])]
        )
        (proj / "youtube_upload_kit.txt").write_text("\n".join(txt), encoding="utf-8")
        R.stage("seo", "done")

        report = {
            "topic": topic,
            "video": str(final),
            "thumbnail": str(thumb),
            "srt": str(proj / "subtitles_en.srt"),
            "narration_mode": narration_mode,
            "voice_engine": tts.engine,
            "speech_seconds": speech_total,
            "srt_entries": len(plan["srt"]),
            "voice_clips": [[st, p] for st, p in plan["voice"]],
            "duration_s": plan["duration"],
            "format": f"{W}x{H}",
            "scenes": len(plan["scenes"]),
            "render_minutes": (time.time() - t_start) / 60,
            "voice": tts.describe(),
            "music": music_desc,
            "probe": info,
        }
        problems = validate_output(report)
        report["validation"] = problems or "passed"
        (proj / "production_report.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
        if problems:
            raise StageError("Final video failed validation: " + "; ".join(problems))
        R.cb({"type": "finished", "video": str(final), "folder": str(proj), "report": report})
        R.msg(f"Finished in {(time.time() - t_start) / 60:.1f} min: {final}")
        # the uploaded video is never published automatically
        return report
    except Cancelled:
        R.cb({"type": "cancelled"})
        R.msg("Cancelled.")
        return None
    except Exception as e:
        if R.cur:
            R.cb({"type": "stage", "stage": R.cur, "state": "error", "msg": str(e)[:80]})
        tb = traceback.format_exc()
        (proj / "error.txt").write_text(tb, encoding="utf-8")
        log.error(tb)
        R.cb({"type": "error", "msg": str(e), "trace": tb})
        raise


def validate_output(report):
    """Independent checks on the finished files. Returns a list of problems (empty = passed).

    In narration_mode "none" (voice-over ready) a missing/silent narration is expected and accepted;
    subtitle timing is then checked against the planned narration timeline instead of audio."""
    no_voice = report.get("narration_mode") == "none"
    import re as _re
    import subprocess as _sp
    from . import compose

    problems = []
    video = Path(report.get("video", ""))
    if not video.exists() or video.stat().st_size < 10_000:
        return [f"final MP4 missing or empty: {video}"]
    info = compose.probe(video)
    streams = info.get("streams", [])
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    if dur <= 0:
        problems.append("final MP4 has zero duration")
    if abs(dur - report.get("duration_s", dur)) > 1.5:
        problems.append(f"duration {dur:.1f}s differs from plan {report.get('duration_s'):.1f}s")
    if not any(st.get("codec_name") == "h264" for st in streams):
        problems.append("no H.264 video stream")
    if not any(st.get("codec_name") == "aac" for st in streams):
        problems.append("no AAC audio stream")
    # decode the whole file once: catches corrupt/unplayable output, and measures loudness
    r = _sp.run(
        [config.ffmpeg(), "-v", "error", "-i", str(video), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
        creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0),
    )
    if r.returncode != 0 or "error" in (r.stdout + "").lower():
        problems.append("ffmpeg could not decode the final video: " + r.stderr[-300:])
    r2 = _sp.run(
        [config.ffmpeg(), "-i", str(video), "-af", "volumedetect", "-vn", "-f", "null", "-"],
        capture_output=True,
        text=True,
        creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0),
    )
    m = _re.search(r"mean_volume:\s*(-?[\d.]+) dB", r2.stderr)
    mean_db = float(m.group(1)) if m else -99
    report["mean_volume_db"] = mean_db
    if mean_db < -40 and not no_voice:
        problems.append(f"audio is near-silent (mean {mean_db} dB)")
    if report.get("voice_engine") == "silent" and not no_voice:
        problems.append("narration was a silent placeholder (no TTS engine)")
    # subtitles: present, ordered, inside the video, and each line overlaps real narration audio
    srt = Path(report.get("srt", ""))
    if not srt.exists():
        problems.append("subtitle file missing")
    else:
        times = []
        for a, b in _re.findall(r"(\d\d:\d\d:\d\d,\d{3}) --> (\d\d:\d\d:\d\d,\d{3})", srt.read_text(encoding="utf-8")):

            def ts(x):
                h, m_, s_ = x.split(":")
                return int(h) * 3600 + int(m_) * 60 + float(s_.replace(",", "."))

            times.append((ts(a), ts(b)))
        if not times:
            problems.append("subtitle file is empty")
        for k, (a, b) in enumerate(times):
            if b <= a or (k and a < times[k - 1][1] - 0.01) or b > dur + 0.5:
                problems.append(f"subtitle {k + 1} has invalid timing {a:.2f}-{b:.2f}")
                break
        clips = report.get("voice_clips", [])
        if clips and times and not no_voice:
            from .tts import read_wav

            spans = []
            for st, p in clips:
                a_, sr = read_wav(p)
                spans.append((st, st + len(a_) / sr))
            unsynced = [t for t in times if not any(min(t[1], e) - max(t[0], s0) > 0.05 for s0, e in spans)]
            if unsynced:
                problems.append(f"{len(unsynced)} subtitle lines do not overlap any narration audio (first at {unsynced[0][0]:.2f}s)")
            report["subtitle_sync"] = f"{len(times) - len(unsynced)}/{len(times)} subtitle lines overlap narration"
    return problems
