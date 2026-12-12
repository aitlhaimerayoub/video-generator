"""Check every dependency and print install instructions for anything missing."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ggt import deps  # noqa: E402

if __name__ == "__main__":
    text, ok, _ = deps.write_report(online="--offline" not in sys.argv)
    print(text)
    sys.exit(0 if ok else 1)
