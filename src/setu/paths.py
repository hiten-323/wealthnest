from __future__ import annotations

from pathlib import Path


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / "data" / "universe" / "ind_nifty50list.csv").exists():
            return candidate
    raise FileNotFoundError("Could not locate the Setu data directory")


def data_dir() -> Path:
    return repo_root() / "data"


def artifact_dir() -> Path:
    path = repo_root() / "artifacts"
    path.mkdir(parents=True, exist_ok=True)
    return path
