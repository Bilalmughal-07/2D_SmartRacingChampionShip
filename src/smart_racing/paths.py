"""Resource and save locations for source runs and frozen executables."""

import os
import sys
from pathlib import Path


def resource_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))


def data_root() -> Path:
    override = os.environ.get("SMART_RACING_DATA_DIR")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
        return base / "SmartRacingChampionship"
    return resource_root() / "data"
