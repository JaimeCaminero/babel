from pathlib import Path

from babel.adapters.windows_performance import configure_inference_threads, disable_power_throttling
from babel.ui.main_window import run_app


def main() -> None:
    # Before any inference runtime loads: OpenMP reads its thread count only once.
    configure_inference_threads()
    disable_power_throttling()
    project_root = Path(__file__).resolve().parents[2]
    run_app(project_root / ".models")
