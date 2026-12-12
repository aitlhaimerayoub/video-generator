# Installation

## Windows (recommended)

1. Install [Git](https://git-scm.com/) and clone the repository:
   ```bat
   git clone https://github.com/aitlhaimerayoub/video-generator.git
   cd video-generator
   ```
2. Double-click **`setup.bat`** (5–15 minutes, one time). It runs `scripts\windows\setup.ps1`, which:
   - finds Python 3.10+ (installs Python 3.12 with `winget` if none is found);
   - creates `.venv` and installs `requirements.txt`;
   - makes `src\ggt` importable inside `.venv` (a `.pth` file, so `python -m ggt.voices …` works);
   - installs Piper TTS (`pip install piper-tts`, or the standalone `piper.exe` as a fallback);
   - downloads FFmpeg into `tools\ffmpeg` if FFmpeg is not on `PATH`;
   - downloads public-domain English Piper voices into `data\voices`;
   - downloads Natural Earth map data into `data\ne`;
   - creates a desktop shortcut and runs the dependency check (`scripts\doctor.py`).

   Options: `setup.bat -SkipVoices`, `-SkipMapData`, `-WithBlender` (optional, not required).
3. Start the app with the desktop shortcut or **`run_app.bat`**.

All downloads are free; setup log: `logs\setup_log.txt`.

### Extra voices
French and Arabic voices are installed from the app (**Install voice…**) or with:
```bat
.venv\Scripts\python.exe -m ggt.voices install fr_FR-gilles-low
```
Voices with a clear licence are downloaded automatically when needed. The Arabic voice asks for consent first because its
model card states no licence.

## Manual setup (any OS, for development)

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -r requirements-dev.txt
python -m pip install piper-tts # optional: narration
```

Install FFmpeg with your package manager (`apt install ffmpeg`, `winget install Gyan.FFmpeg`, `brew install ffmpeg`).
Map scenes need the Natural Earth files listed in `src/ggt/deps.py`; setup downloads them from
`https://github.com/nvkelso/natural-earth-vector` into `data/ne`.

Run the scripts directly (they add `src/` to `sys.path`):
```bash
python scripts/doctor.py --offline
python scripts/generate.py "Egypt: How the Nile Shaped a Nation" --minutes 1
```

The desktop GUI needs tkinter (bundled with the python.org Windows installer; `apt install python3-tk` on Debian/Ubuntu).

## Upgrading an existing installation

Before this repository was organised, the app ran from a flat folder (`app_gui.py`, `ggt\` at the root). To move to this
layout, keep your `data\`, `output\`, `tools\` and `.venv\` folders and copy them into the cloned repository, then run
`setup.bat` once more to refresh the shortcut and the `.pth` file. These folders are ignored by Git.
