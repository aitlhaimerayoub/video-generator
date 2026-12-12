"""Final assembly with FFmpeg: concat scene segments, mux the mixed audio, loudness-normalise."""

import json
import subprocess
from pathlib import Path

from . import config

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_srt(entries, path):
    lines = []
    for i, (a, b, txt) in enumerate(entries, 1):
        lines += [str(i), f"{srt_time(a)} --> {srt_time(b)}", txt, ""]
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def concat_and_mux(segments, audio_wav, out_mp4, workdir):
    ff = config.ffmpeg()
    lst = Path(workdir) / "segments.txt"
    lst.write_text("".join(f"file '{Path(s).resolve().as_posix()}'\n" for s in segments), encoding="utf-8")
    video_only = Path(workdir) / "video_only.mp4"
    subprocess.run(
        [ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(video_only)],
        check=True,
        creationflags=NOWIN,
    )
    # loudness normalisation to YouTube's -14 LUFS target
    subprocess.run(
        [
            ff,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(video_only),
            "-i",
            str(audio_wav),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        check=True,
        creationflags=NOWIN,
    )
    video_only.unlink(missing_ok=True)
    return out_mp4


def probe(path):
    fp = config.ffprobe()
    if not fp:
        return {}
    out = subprocess.run(
        [fp, "-v", "error", "-show_entries", "format=duration,size:stream=codec_name,width,height,r_frame_rate", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        creationflags=NOWIN,
    )
    try:
        return json.loads(out.stdout)
    except Exception:
        return {}


def extract_frame(video, t, out_png):
    subprocess.run(
        [config.ffmpeg(), "-y", "-loglevel", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(out_png)],
        check=True,
        creationflags=NOWIN,
    )
    return out_png
