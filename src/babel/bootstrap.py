from pathlib import Path

from babel.ui.main_window import run_app


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    run_app(project_root / ".models")
