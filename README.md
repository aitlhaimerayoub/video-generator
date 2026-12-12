# video-generator — GeoGlobeTales Video Factory

[![CI](https://github.com/aitlhaimerayoub/video-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/aitlhaimerayoub/video-generator/actions/workflows/ci.yml)

A Windows desktop studio that turns a topic into a finished, narrated documentary or story video. Everything runs
**locally and for free**: no subscriptions, no API keys, no cloud generation, and nothing is ever uploaded.

- **Studio:** any topic (geography, history, mystery, science, true stories, storytelling…). It produces English, French
  or Arabic videos as YouTube Shorts / TikTok / Reels (9:16), landscape YouTube (16:9) or a custom resolution.
- **Classic geography:** the original English map documentary pipeline. It renders a 3D globe intro, fly-to camera moves,
  highlighted borders, rivers, cities and stat cards.
- **Story mode:** renders a hand-authored script and scene list (`stories/*.json`), for example Arabic history documentaries.

Research uses free sources (Wikipedia, Wikidata, Wikimedia Commons, World Bank, Natural Earth). Factual scripts are
**extractive**: every narrated fact comes from a cited source, and invented stories are only made from the user's own
script and are labelled *FICTION*.

## Features

| Area | What it does |
|---|---|
| Research | Multilingual Wikipedia + Wikidata + Commons (freely licensed images only), disk cache, retries, off-topic filter |
| Fact status | Each sentence labelled corroborated / single-source / user-provided; `fact_check.md` report |
| Creative Director | Chooses a technique per sentence and writes `creative_plan.md` |
| Motion graphics | Kinetic titles, counters, timelines, bar charts, callouts, parallax, split screen, archival paper, particles, map zooms |
| Voice | Local [Piper](https://github.com/rhasspy/piper) neural TTS, voice matched to the language; or no narration (timed for your own voice-over) |
| Subtitles | Burned-in "cinema" captions with word highlighting (EN/FR), Arabic shaping (libraqm or built-in fallback), `.srt` export |
| Audio | Original procedural music and sound effects (no Content ID issues), voice ducking, -14 LUFS loudness |
| Rendering | Pillow + NumPy frames piped to FFmpeg (H.264/AAC), scene cache, parallel scene rendering on several CPU cores |
| Quality control | Frame count, resolution, decode errors, black/static frames, audio tracks, subtitle timing |
| Export | Final MP4, clean MP4, script, subtitles, SEO text with source and image credits, thumbnail, production report |

## Requirements

- Windows 10/11 (the desktop app and launchers are Windows-first; the Python core and tests also run on Linux)
- Python 3.10 or newer
- FFmpeg (installed by `setup.bat` if missing)
- Internet for the first setup and for Wikipedia research; rendering itself is offline

## Quick start (Windows)

```bat
git clone https://github.com/aitlhaimerayoub/video-generator.git
cd video-generator
setup.bat      :: one time: venv, Python packages, Piper, FFmpeg, public-domain voices, Natural Earth data
run_app.bat    :: start the desktop app (setup also creates a desktop shortcut)
```

Type a topic, choose language, format, duration, production style and narration, then click **Generate**. Results are
written to `output\<date>_<topic>\`.

### Command line

```bat
.venv\Scripts\python.exe scripts\generate.py "Why Chile Is So Long" --minutes 3 --format shorts
.venv\Scripts\python.exe scripts\make_story_video.py stories\appel_au_dela_fr.json
.venv\Scripts\python.exe scripts\doctor.py            :: dependency check with install hints
```

## Project structure

```
video-generator/
├── src/ggt/               Application package
│   ├── gui.py             Desktop dashboard (tkinter)
│   ├── studio.py          Studio pipeline (any topic, EN/FR/AR)
│   ├── pipeline.py        Classic geography pipeline
│   ├── story.py           Story mode (hand-authored JSON)
│   ├── director.py        Creative Director (technique per scene)
│   ├── research*.py, topic.py, factcheck.py, studio_script.py, scriptwriter.py
│   ├── tts.py, voices.py, audio.py, compose.py, seo.py, thumbnail.py
│   └── render/            Frame renderers (maps, globe, motion graphics, noir, stage, overlays…)
├── scripts/               Entry points: app_gui.py, generate.py, doctor.py, make_story_video.py
│   └── windows/           setup.ps1 and secondary .bat launchers
├── stories/               Hand-authored story JSON files and their builder scripts
├── assets/                Fonts (SIL OFL), app icon; optional licensed music goes in assets/music
├── tests/                 pytest unit tests, fixtures, offline/live end-to-end harnesses
├── docs/                  Architecture, installation, configuration, usage, development, Studio notes
├── setup.bat, run_app.bat One-click setup and launch
└── pyproject.toml         Metadata, dependencies, pytest and ruff configuration
```

Runtime folders are created next to the code and are **not** version-controlled: `.venv/`, `data/` (downloaded map data,
voices, research cache, preferences), `output/`, `logs/` and `tools/` (FFmpeg/Piper binaries).

## Development

```bash
python -m pip install -r requirements-dev.txt
python -m pytest            # unit tests (Natural Earth tests skip if data/ne is missing)
ruff check . && ruff format --check .
python tests/studio_offline.py fr 20 "Shorts 9:16 (1080x1920)" normal   # offline end-to-end render
```

See [docs/development.md](docs/development.md) for the branch, commit and CI workflow.

## Documentation

- [Architecture](docs/architecture.md): modules, pipelines and data flow
- [Installation](docs/installation.md): Windows setup, manual setup, Linux
- [Configuration](docs/configuration.md): environment variables, folders, voices
- [Usage](docs/usage.md): app, command line, story mode, outputs
- [Development](docs/development.md): tests, linting, CI, contributing workflow
- [Studio notes](docs/studio.md): the 12 Studio stages and creative upgrade

## Known limitations

- Factual scripts are extractive, so the wording is encyclopedic. A local Ollama model (optional) can polish or translate it.
- Visual quality depends on what Wikimedia Commons offers for a topic. There is no paid AI image or video generation.
- Maps zoom and highlight places but do not animate routes, borders or territorial expansion over time.
- Bar charts appear only when a sentence gives two comparable values.
- Arabic captions are highlighted per caption, not per word.
- The Arabic Piper voice (`ar_JO-kareem-medium`) has no licence stated on its model card, so the app asks before downloading it.
- Rendering is CPU-only; GPU encoding is not used.

## Data, assets and credits

Natural Earth (public domain) · Wikipedia text (CC BY-SA 4.0, attributed in each video description) · Wikidata (CC0) ·
World Bank (CC BY 4.0) · Wikimedia Commons images (per-file licence, credited automatically) · Piper voices (licence per
voice, shown in the app) · Fonts: Inter and Anton (SIL OFL 1.1, see `assets/fonts/`) · Music and SFX: generated by the app.

## Licence

No licence has been chosen yet, so all rights are reserved by the author. A `LICENSE` file will be added once the
licence is decided.

## Security

Please read [SECURITY.md](SECURITY.md) before reporting a vulnerability.
