"""Muat font Poppins yang dibundel (OFL) agar tampilan konsisten tanpa internet."""
from __future__ import annotations

import sys
from pathlib import Path

from . import theme


def font_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    frozen = base / "progress_monitor" / "ui" / "fonts"
    return frozen if frozen.exists() else Path(__file__).resolve().parent / "fonts"


def load_fonts() -> str:
    """Daftarkan font ke Qt & matplotlib. Mengembalikan nama keluarga yang dipakai."""
    from PySide6.QtGui import QFontDatabase
    files = sorted(font_dir().glob("Poppins-*.ttf"))
    ok = False
    for f in files:
        ok |= QFontDatabase.addApplicationFont(str(f)) >= 0
    try:
        import matplotlib
        from matplotlib import font_manager
        for f in files:
            font_manager.fontManager.addfont(str(f))
        if files:
            matplotlib.rcParams["font.family"] = theme.FONT
    except Exception:  # noqa: BLE001
        pass
    return theme.FONT if ok else "Segoe UI"
