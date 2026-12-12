# Architecture

GeoGlobeTales Video Factory is a single Python package, `ggt` (in `src/ggt`), with three production pipelines that share
research, voice, audio, rendering and export modules. The desktop GUI and the command-line scripts are thin front-ends.

```
            ┌──────────── front-ends ────────────┐
            │ gui.py (tkinter)   scripts/*.py    │
            └──────┬───────────────┬─────────────┘
                   │               │
   ┌───────────────▼──┐  ┌─────────▼────────┐  ┌──────────────────┐
   │ studio.py        │  │ pipeline.py      │  │ story.py         │
   │ any topic EN/FR/AR│  │ classic geography│  │ hand-authored JSON│
   └──┬───────────────┘  └────────┬─────────┘  └───────┬──────────┘
      │ topic → research_multi → studio_script → director   │
      │                 research → factcheck → scriptwriter → planner
      └────────────────────────────┬────────────────────────┘
                                   ▼
        tts / voices  →  audio  →  render/*  →  compose (FFmpeg)  →  QC + export (seo, thumbnail)
```

## Pipelines

### Studio (`studio.py`)
Twelve stages, each reported to the GUI through a callback: analysis, research, factcheck, script, plan, visuals, voice,
subtitles, audio, render, qc, export.

1. `topic.py` detects language and category and extracts keywords.
2. `research_multi.py` queries Wikipedia (topic language, then langlinks and English), Wikidata and Wikimedia Commons.
   Every source is isolated (retries, timeouts, disk cache in `data/cache`), so one failing source never stops production.
3. `studio_script.py` writes an **extractive** script: factual sentences are taken from the sources and labelled with
   their fact status.
4. `director.py` (Creative Director) chooses a technique for every visual beat, such as kinetic title, counter, timeline,
   chart, callout, parallax, split screen, archival paper, particles, map or photo. It also avoids repeating a technique
   and writes `creative_plan.md`.
5. The plan becomes a story JSON rendered by `story.py`. Voice comes from `tts.py`/`voices.py`, music and SFX from
   `audio.py`, and the final mux and loudness normalisation from `compose.py`.
6. QC checks the output file. Export writes the MP4s, script, subtitles, SEO text, thumbnail and `production_report.json`.

### Classic geography (`pipeline.py`)
English map documentaries: `research.py` (Wikipedia, Wikidata, World Bank) → `factcheck.py` (cross-source checks of
population, area, borders) → `scriptwriter.py` (beats tied to visuals; optional local Ollama polishing that rejects new
numbers or names) → `planner.py` (scene-by-scene plan) → `render/scenes.py` (globe, map, card and chart scenes).

### Story mode (`story.py`)
Renders a JSON file listing scenes (`map`, `globe`, `landscape`, `illustrated`, `noir`, `stage`, `outro`…), narration
lines and subtitles. Narration is either Piper (`"narration_engine": "piper"`) or none (voice-over ready). Studio reuses
this renderer.

## Rendering (`src/ggt/render`)

| Module | Responsibility |
|---|---|
| `scenes.py` | Frame loop, FFmpeg encoder (raw RGBA → libx264), scene dispatch, subtitles, scene cache |
| `basemap.py`, `globe.py`, `illustrated.py` | Map layers (matplotlib Agg), 3D globe, antique-map theme |
| `motion.py` | Motion-graphics components (`mg_*` shots) |
| `noir.py` | Cinematic photo and atmosphere shots, grading, grain, intro transitions |
| `stage.py`, `characters.py` | Cartoon stage scenes and original 2D character rig |
| `landscape.py` | Procedural parallax environments |
| `overlays.py` | Text sprites, cards, charts, subtitle styles |
| `style.py`, `arabic_shaper.py` | Palette and fonts; Arabic shaping fallback when Pillow lacks libraqm |

Each scene is rendered to its own MP4 segment, keyed by a hash of its spec, so unchanged scenes are reused. Story and
Studio render `noir` and `stage` scenes in parallel worker processes (`GGT_WORKERS`). If a scene fails, a safe fallback
scene is rendered instead and recorded as an auto-correction.

## Runtime layout

`config.py` resolves the repository root and creates the runtime folders on import:

| Folder | Content |
|---|---|
| `data/ne` | Natural Earth GeoJSON (downloaded by setup) |
| `data/voices` | Piper voice models |
| `data/cache` | HTTP research cache |
| `data/user_prefs.json` | GUI preferences (e.g. voice consent) |
| `output/` | One folder per project |
| `logs/` | `ggt.log`, setup and test logs |
| `tools/` | FFmpeg / Piper binaries downloaded by setup |

## Design principles

- **Local and free:** only keyless public sources; optional tools (Ollama, Blender) are detected and never required.
- **No invented facts:** extractive scripts, fact-status labels, and on-screen numbers copied from sourced sentences.
- **Fail soft:** missing sources, images or scenes degrade gracefully and are reported, never silently hidden.
- **Low memory:** frames are streamed to FFmpeg; map layers are capped in size.
