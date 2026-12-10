"""Utilitas formula Excel."""
from __future__ import annotations

import re

from openpyxl.utils import column_index_from_string

REF_RE = re.compile(r"(\$?)([A-Z]{1,3})(\$?)(\d+)(?![\d(])")


def to_relative(formula: str, row: int, col: int) -> str:
    """Normalisasi referensi A1 -> R1C1 relatif agar pola antar-baris bisa dibandingkan."""
    def repl(m: re.Match) -> str:
        c_abs, c, r_abs, r = m.groups()
        ci, ri = column_index_from_string(c), int(r)
        cs = f"C{ci}" if c_abs else f"C[{ci - col}]"
        rs = f"R{ri}" if r_abs else f"R[{ri - row}]"
        return rs + cs
    return REF_RE.sub(repl, formula)
