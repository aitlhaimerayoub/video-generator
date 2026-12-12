# Contributing

Thanks for helping improve GeoGlobeTales Video Factory.

## Before you start

- Read [docs/architecture.md](docs/architecture.md) and [docs/development.md](docs/development.md).
- For anything larger than a small fix, open an issue first to discuss the change.
- The project is **local and free by design**: do not add paid services, API keys, cloud generation, telemetry or
  automatic uploads.
- Never add content that invents facts or presents AI reconstructions as real archival material.
- Only add assets (fonts, images, audio, voices) whose licence allows redistribution, and note the licence.

## Making a change

1. Fork the repository and create a branch from `main` (`feature/…`, `fix/…`, `docs/…`).
2. Set up a development environment: `python -m pip install -r requirements-dev.txt`.
3. Make focused commits with [Conventional Commits](https://www.conventionalcommits.org/) messages.
4. Run the checks:
   ```bash
   ruff check .
   ruff format --check .
   python -m pytest
   ```
5. If you changed rendering, also run an offline end-to-end render (`python tests/studio_offline.py fr 20 "Shorts 9:16 (1080x1920)" normal`)
   and look at a few frames.
6. Update documentation and add a line under *Unreleased* in `CHANGELOG.md`.
7. Open a pull request and complete the template.

## Code style

- Python 3.10+, formatted with `ruff format` (line length 140).
- Keep modules focused; reuse `ggt.util`, `ggt.config` and the existing renderers instead of duplicating code.
- Handle failures gracefully: a missing source, image or scene must degrade with a clear message, never crash silently.
- Never commit generated videos, downloaded data, caches, logs, virtual environments or secrets.
