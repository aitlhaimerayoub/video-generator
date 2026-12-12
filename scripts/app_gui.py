"""Start the GeoGlobeTales desktop app (used by run_app.bat and the desktop shortcut)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ggt.gui import main  # noqa: E402

if __name__ == "__main__":
    main()
