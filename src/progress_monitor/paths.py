"""Lokasi data aplikasi (di samping .exe saat dipaketkan, atau folder kerja saat pengembangan)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def data_dir() -> Path:
    d = Path(os.environ.get("PPM_DATA_DIR") or app_dir() / "data")
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return data_dir() / "monitoring.db"


def backup_dir() -> Path:
    d = data_dir() / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d
