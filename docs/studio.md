# GeoGlobeTales Studio – upgrade notes (milestone 1)

## Launch
- Double-click `run_app.bat`. The dashboard now opens in **Studio** mode.
- `Engine` → *Studio (any topic, EN/FR/AR)* = new multi-category, multilingual pipeline.
  *Classic geography (English, maps)* = the original pipeline, untouched.
- Live test matrix (needs Internet): `scripts\windows\run_studio_tests.bat` (add `--long` for the 5-minute landscape test).
  Report: `logs\studio_test_report.md`.

## Install (nothing new to install)
No new Python packages. Extra narrator voices are optional and free:
- In the app: **⬇ Install voice…**, or
  `.venv\Scripts\python.exe -m ggt.voices install fr_FR-gilles-low` (works after `setup.bat`, which makes `src\ggt` importable)
- English: en_US-norman-medium / en_US-john-medium / en_GB-cori-high (public domain; already installed by setup.bat)
- French: fr_FR-gilles-low (male, CC0 dataset), fr_FR-siwis-medium (female, CC BY 4.0 – credit added to the description automatically)
- Arabic: ar_JO-kareem-medium (male) – **licence not stated on its model card**: the app warns before download.

## What Studio does (12 stages)
1. **Topic analysis** – language (EN/FR/AR) and category (geography, history, mystery, documentary, science, storytelling) detected
   from the topic; both can be forced in the UI.
2. **Research** – Wikipedia in the chosen language → English Wikipedia → keyword searches → Wikidata entity search →
   Wikimedia Commons (freely licensed images only). Each source is tried separately with retries, timeouts and a disk cache;
   a failing source never stops the production. Off-topic pages (lists, films, controversies…) are skipped.
3. **Fact status** – every narrated sentence is labelled: corroborated (its numbers appear in a 2nd source), single-source,
   user-provided, or connector (no factual claim). `fact_check.md`.
4. **Script** – extractive: factual sentences come from the cited sources (nothing invented); hook first, intro, development,
   closing question (mystery) or call to action. Fitted to the duration. Modes: automatic, user-provided, improve (needs Ollama).
   No same-language sources → translation with the local Ollama model if installed, otherwise a clear message with options.
   No sources at all → clear message; fiction is only made from the user's own script and is **labelled FICTION** on screen,
   in the narration and in the description.
5. **Scene plan** – one scene per narration line; photo scenes (Ken Burns, cover-crop for 9:16, never stretched), map scenes
   for geography, atmospheric scenes when no image is available.
6. **Visuals** – images downloaded and verified; a broken image is skipped (logged), never a black scene.
7. **Voice** – Piper, voice matched to the language (never an English voice for FR/AR), speed control, voice preview button.
   Narration timed from the real audio; sentences are removed (never the hook) if the speech would be longer than the video.
8. **Subtitles** – large bold "cinema" style, outline + soft box, 1–2 lines (text shrinks instead of being cut), lower safe area
   (position selectable), Arabic shaped RTL (libraqm). SRT exported.
9. **Music & SFX** – original procedural score chosen by style (suspense / orchestral / adventure / modern / Hijaz for Arabic
   history), transitions, impacts, rain for mystery; voice ducking.
10. **Render** – 1080×1920 or 1920×1080, 30 fps, H.264 + AAC. A scene that fails to render is re-rendered with a safe
    fallback look (reported as an auto-correction).
11. **Quality control** – frame count, resolution, fps, decode errors, audio tracks, no black frames, no static seconds,
    subtitles inside narration windows, language of subtitles, Arabic shaping engine present, narration not longer than video.
12. **Export** – `final_video.mp4`, clean video, `script.txt/.md`, `subtitles_<lang>.srt`, `seo.txt` (title, description, sources,
    image credits, hashtags), `research_references.md`, `thumbnail.png`, `production_report.json`, `project_settings.json`.
    **Previous projects…** reopens any project's settings. Nothing is ever uploaded.

## Known limitations (honest list)
- Factual scripts are extractive: wording is encyclopedic; with Ollama installed it can be polished locally.
- Translation EN→FR/AR needs Ollama (optional). Without it, the chosen language must have Wikipedia coverage.
- Visual quality depends on what Wikimedia Commons has for the topic; there is no paid AI image/video generation.
- Word-by-word (karaoke) subtitle highlighting works for English and French; Arabic captions are highlighted per caption, not per word.
- Piper "low" voices (French gilles) sound less natural than commercial voices.


## Creative upgrade (AI Creative Director + motion graphics)
- **Production**: Hybrid Automatic (recommended), VOX-inspired Documentary, Creative Motion Graphics, Cinematic Documentary,
  Animated Explainer, or Classic Studio (photos only). **Intensity**: Minimal, Professional, Highly Dynamic, Cinematic Premium.
- The Creative Director (`src/ggt/director.py`) chooses a technique for every visual beat and writes `creative_plan.md`
  (scene title, time, narration, visual concept, art direction, technique, camera, transition, sound, subtitles, render instructions).
- Motion library (`src/ggt/render/motion.py`): KineticTitle, AnimatedCounter, TimelineReveal, DataChartReveal, AnimatedCallout,
  ImageParallax, SplitScreenComparison, ArchivalPaper, ParticleBackground (+ MapZoom, Ken Burns photos, transitions).
- Numbers, years and labels on screen are copied from the sourced sentences or the image's own Commons title - never invented.
- Rendered with the existing Python/FFmpeg engine in parallel on several CPU cores (no Remotion/Node install needed).
