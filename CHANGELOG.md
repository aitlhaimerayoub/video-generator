# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- GitHub repository setup: README, documentation in `docs/`, contributing guide, security policy, issue and pull
  request templates, CI workflow (lint, tests on Ubuntu and Windows, compile check) and Dependabot.
- `pyproject.toml` with project metadata, pytest and ruff configuration; `requirements-dev.txt`.
- `setup.ps1` registers `src/` in the virtual environment so `python -m ggt.voices` keeps working.

### Changed
- Source moved to a `src/ggt` layout; entry points moved to `scripts/`, secondary Windows launchers to `scripts/windows/`.
  `setup.bat` and `run_app.bat` stay at the root and work as before.
- `app_gui.py` became the `ggt.gui` module (launched by `scripts/app_gui.py`).
- `README_STUDIO.md` moved to `docs/studio.md`.
- Codebase formatted with `ruff format`; `fonttools` declared explicitly in requirements.

### Fixed
- Removed 17 unused imports and 16 unused variables; the noir renderer no longer builds an unused grain bank per scene.
- The narration test is skipped instead of failing when FFmpeg is not installed.

## [1.0.0]

State of the project when it was imported into this repository:

- Classic geography documentary pipeline (English, maps, globe, fact-checking, Piper narration, SEO kit).
- Story mode for hand-authored scripts, including Arabic history documentaries and character comedy Shorts.
- Studio: any topic and category, English/French/Arabic, Shorts/landscape/custom formats, multilingual research, extractive
  scripts with fact status, karaoke subtitles, Arabic shaping fallback, parallel rendering, quality control.
- AI Creative Director and motion-graphics library (kinetic titles, counters, timelines, charts, callouts, parallax,
  split screen, archival paper, particles), production styles and creative intensity.
