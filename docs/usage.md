# Usage

## Desktop app

Start with `run_app.bat` or the desktop shortcut. Choose the engine:

- **Studio (any topic · EN/FR/AR):** enter an idea and choose Category, Language, Production style (Hybrid Automatic,
  VOX-inspired Documentary, Creative Motion Graphics, Cinematic Documentary, Animated Explainer, Classic Studio), Creative
  intensity, mood and music, script mode (automatic / user-provided / improve), format (incl. custom resolution), duration
  (minutes + seconds) and narration voice. **Previous projects…** reopens the settings of any earlier project.
- **Classic geography (English maps):** the original map documentary pipeline.

Click **Generate** and follow the progress bar and stage list. When it finishes, open the video or the output folder.

## Command line

```bat
:: Classic geography pipeline
.venv\Scripts\python.exe scripts\generate.py "Egypt: How the Nile Shaped a Nation" --minutes 3
.venv\Scripts\python.exe scripts\generate.py "Why Chile Is So Long" --minutes 1 --format shorts --narration none
```

| Flag | Values |
|---|---|
| `--minutes` | Length in minutes (float) |
| `--format` | `youtube` (1920×1080), `shorts` (1080×1920), `preview` (1280×720) |
| `--voice` | Installed Piper voice name |
| `--detail` | Map detail `50m` (default) or `10m` |
| `--no-llm` | Do not use a local Ollama model even if installed |
| `--narration` | `piper` (default) or `none` (voice-over ready) |

Exit codes: `0` success, `1` failure, `2` cancelled / no video, `3` output validation failed.

## Story mode

Write a story JSON (see `stories/` for complete examples; the `build_*.py` scripts generate them) and render it:

```bat
.venv\Scripts\python.exe scripts\make_story_video.py stories\yusuf_ibn_tashfin_ar.json
.venv\Scripts\python.exe scripts\make_story_video.py stories\appel_au_dela_fr.json --no-voice
```

Or use the launchers in `scripts\windows\` (`make_story_video.bat`, `make_appel_short.bat`).

## Recording your own voice-over

Choose **None - I will record my own voice** (GUI) or `--narration none` (CLI). No TTS runs, the video is timed from a
normal reading pace, and `narration_script_timed.txt` lists every line with its start and end time. Story-mode renders
include a clean copy (no subtitles, no audio), the `.srt` file, the timed script and a separate music/SFX stem.

## Outputs

Studio projects (`output\<date>_<topic>\`):

| File | Content |
|---|---|
| `final_video.mp4` | Final video (H.264 + AAC) |
| `*_clean_no_subtitles_no_audio.mp4` | Same picture without subtitles or audio (for re-editing) |
| `script.txt` / `script.md` | Narration with sources |
| `subtitles_<lang>.srt` | Subtitles |
| `seo.txt` | Title, description, sources, image credits, hashtags |
| `research_references.md`, `fact_check.md` | Sources and fact status of every sentence |
| `creative_plan.md` | Scene-by-scene creative plan |
| `thumbnail.png` | Thumbnail |
| `production_report.json`, `project_settings.json` | QC results, warnings, settings |

Classic projects also include `youtube_upload_kit.txt`, `production_plan.md` and a `scenes\` folder of cached segments.

Always review the script and fact-check report before publishing. **Videos are never uploaded automatically.**

## Tests on your PC

- `scripts\windows\make_test_video.bat`: unit tests and a 3-minute classic render.
- `scripts\windows\run_studio_tests.bat [--long]`: live Studio test matrix (needs Internet). Report: `logs\studio_test_report.md`.
