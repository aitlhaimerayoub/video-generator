# Development

## Setup

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install -r requirements-dev.txt
```

FFmpeg on `PATH` is needed for rendering and for the narration test (which is skipped without it). Natural Earth data in
`data/ne` is needed for the map tests (which are skipped without it).

## Checks

```bash
ruff check .                 # lint: syntax errors, pyflakes, bugbear
ruff format --check .        # formatting (line length 140)
python -m pytest             # unit tests
```

End-to-end render without Internet (fixture texts and generated test images; English needs a populated `data/cache`):

```bash
python tests/studio_offline.py fr 20 "Shorts 9:16 (1080x1920)" normal
python tests/studio_offline.py ar 30 "Shorts 9:16 (1080x1920)" missing_image
```

Scenarios: `normal`, `no_wiki`, `missing_voice`, `missing_image`, `render_fail`, `cross_lang`. Environment overrides:
`GGT_STYLE`, `GGT_INTENSITY` (production style and intensity for the harness), `GGT_WORKERS`, `GGT_FORCE_BASIC_TEXT=1`.

Live tests (Internet, real Wikipedia/Commons, Windows): `scripts\windows\run_studio_tests.bat`.

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

- **lint:** `ruff check` and `ruff format --check`;
- **test:** pytest on Ubuntu (Python 3.10–3.13, with FFmpeg and Natural Earth data) and on Windows (Python 3.12);
- **compile:** byte-compiles every file with warnings treated as errors.

Dependabot (`.github/dependabot.yml`) opens weekly update PRs for pip packages and GitHub Actions.

## Workflow

1. Branch from `main` with a descriptive prefix: `feature/…`, `fix/…`, `refactor/…`, `docs/…`, `ci/…`, `chore/…`.
2. Keep commits small and use [Conventional Commits](https://www.conventionalcommits.org/) messages
   (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `ci:`, `chore:`, `style:`).
3. Run the checks above before pushing.
4. Open a pull request and fill in the template. CI must pass before merging.
5. Add a line to `CHANGELOG.md` under *Unreleased*.

## Project rules

These rules come from the project owner and apply to every change:

- No paid services, subscriptions, API keys or cloud generation without the owner's approval.
- Never upload videos automatically.
- Never invent historical facts, statistics, quotations or sources. Never present AI reconstructions as archival images.
- Only properly licensed or original audio and image assets.
- Do not remove working features or replace working modules without understanding their purpose.
- Do not claim a feature works until it has been tested; no placeholder buttons or fake integrations.

## Adding things

- **A motion-graphics component:** add a drawing function in `src/ggt/render/motion.py`, register it in `motion.draw`,
  then give it a weight per production style in `src/ggt/director.py`.
- **A voice:** add it to `CATALOG` in `src/ggt/voices.py` with its licence.
- **A story scene type:** implement it in `src/ggt/render/` and dispatch it from `render/scenes.py`.
