"""Run the Teams process-loopback diagnostic from a source checkout."""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from babel.adapters.audio.windows.process_loopback import main


if __name__ == "__main__":
    raise SystemExit(main())
