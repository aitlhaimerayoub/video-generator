# Configuration

The app needs **no API keys, tokens or passwords**. Settings are chosen in the GUI (or CLI flags) and saved per project in
`output/<project>/project_settings.json`.

## Environment variables (all optional)

The app reads these from the process environment. It does **not** load `.env` files; `.env.example` only documents them.

| Variable | Default | Effect |
|---|---|---|
| `GGT_WORKERS` | `min(scenes, CPU cores − 2, 6)` | Number of parallel processes for rendering `noir`/`stage` scenes. Lower it if RAM is tight. |
| `GGT_FORCE_BASIC_TEXT` | unset | Force the built-in Arabic shaper even if Pillow has libraqm (used by tests to simulate a PC without libraqm). |
| `LOCALAPPDATA` | set by Windows | Used to find a local Ollama installation. |

Set one for a session, for example in `cmd`:
```bat
set GGT_WORKERS=2
run_app.bat
```

## Folders

Paths are defined in `src/ggt/config.py` relative to the repository root (`data/`, `output/`, `logs/`, `tools/`,
`assets/`). They are created automatically and ignored by Git.

## Formats and durations

Built-in formats: YouTube 16:9 (1920×1080), Shorts 9:16 (1080×1920), Preview 16:9 (1280×720), plus **Custom resolution**
in Studio. Studio durations are set in minutes and seconds.

## Optional local tools

| Tool | Used for | Detected at |
|---|---|---|
| FFmpeg | Encoding (required) | `tools/**/ffmpeg(.exe)`, then `PATH` |
| Piper | Narration | `pip` package or `tools/**/piper(.exe)` |
| Ollama | Optional script polishing / translation (local LLM) | `PATH` or `%LOCALAPPDATA%\Programs\Ollama` |
| Blender | Optional (not required) | `PATH` or default install folder |

## Music and sound effects

The score and effects are generated procedurally. To use your own **licensed** music instead, put `.mp3`, `.wav`,
`.ogg`, `.m4a` or `.flac` files in `assets/music/`; one is picked at random per video. Custom sound effects are not
supported yet (`assets/sfx/` is reserved but unused).
