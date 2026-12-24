"""Canonical repository-relative locations for audited raw pipeline inputs."""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_INPUTS = {
    "zenodo_steam_G": Path("data/raw/zenodo_ies/original/steam_G.xlsx"),
    "zenodo_steam_P": Path("data/raw/zenodo_ies/original/steam_P.xlsx"),
    "boiler_completed_archive": Path("data/raw/boiler_2025/original/xinan_completed_data.csv.zip"),
    "boiler_uncompleted_archive": Path("data/raw/boiler_2025/original/xinan_uncompleted_data.csv.zip"),
}


def resolve_raw_input(name: str, *, root: Path = PROJECT_ROOT) -> Path:
    """Resolve a registered raw input from a project root, never the working directory."""
    try:
        relative_path = RAW_INPUTS[name]
    except KeyError as exc:
        raise KeyError(f"Unknown raw pipeline input: {name}") from exc
    return root / relative_path
