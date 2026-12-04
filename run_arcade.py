from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

# Arcade warns that draw_text is slow; it is harmless for this UI, so keep
# the console clean instead of showing it as if it were an error.
warnings.filterwarnings("ignore", message="draw_text is an extremely slow function")

from smart_racing.arcade_ui import ArcadeApp  # noqa: E402
from smart_racing.services.track_loader import load_tracks  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart Racing Championship Arcade Phase 1")
    parser.add_argument("--smoke", action="store_true", help="render one menu frame and exit")
    parser.add_argument("--output", default="docs/screenshots/arcade_main_menu.png")
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--modal", choices=("instructions", "settings", "exit"), default=None)
    parser.add_argument(
        "--screen",
        choices=("menu", "circuits", "explorer", "lab", "race", "dashboard", "quick_setup", "quick_results", "championship_results"),
        default="menu",
    )
    args = parser.parse_args()
    size = (args.width, args.height) if args.width and args.height else None
    ArcadeApp(
        load_tracks(),
        smoke_path=args.output if args.smoke else None,
        size=size,
        initial_modal=args.modal,
        initial_screen=args.screen,
    ).run()


if __name__ == "__main__":
    main()
