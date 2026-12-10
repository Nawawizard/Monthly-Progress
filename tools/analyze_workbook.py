"""Dump struktur workbook referensi untuk menyusun WORKBOOK_MAPPING.md.

Hanya MEMBACA file (read_only); file sumber tidak pernah disimpan ulang.

Pemakaian:
    python tools/analyze_workbook.py "<path workbook.xlsx>" [--out analysis_out]

Keluaran per sheet (di folder --out):
    <sheet>.cells.tsv   : koordinat, formula (jika ada), nilai cache
    <sheet>.formulas.tsv: pola formula unik per kolom (R1C1-relatif) + contoh sel
    summary.md          : daftar sheet, dimensi, merged cells, jumlah formula,
                          sel #REF!/error, sel formula tanpa nilai cache
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter

REF_RE = re.compile(r"(\$?)([A-Z]{1,3})(\$?)(\d+)(?![\d(])")


def to_relative(formula: str, row: int, col: int) -> str:
    """Normalisasi referensi A1 menjadi bentuk relatif agar pola antar-baris bisa dibandingkan."""
    def repl(m: re.Match) -> str:
        c_abs, c, r_abs, r = m.groups()
        ci, ri = column_index_from_string(c), int(r)
        cs = f"C{ci}" if c_abs else f"C[{ci - col}]"
        rs = f"R{ri}" if r_abs else f"R[{ri - row}]"
        return rs + cs
    return REF_RE.sub(repl, formula)


def safe(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", name).strip("_")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("workbook")
    ap.add_argument("--out", default="analysis_out")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    wb_f = load_workbook(args.workbook, data_only=False)  # formula
    wb_v = load_workbook(args.workbook, data_only=True)   # nilai cache

    summary = ["# Ringkasan workbook", "", f"File: `{args.workbook}`", ""]
    for ws in wb_f.worksheets:
        wv = wb_v[ws.title]
        cells_lines = ["coord\tformula\tcached_value"]
        patterns: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        n_formula = 0
        ref_errors, no_cache, errors = [], [], []
        for row in ws.iter_rows():
            for c in row:
                if c.value is None:
                    continue
                v = wv[c.coordinate].value
                is_f = isinstance(c.value, str) and c.value.startswith("=")
                f = c.value if is_f else ""
                if is_f:
                    n_formula += 1
                    patterns[get_column_letter(c.column)][to_relative(f, c.row, c.column)].append(c.coordinate)
                    if "#REF!" in f:
                        ref_errors.append(c.coordinate)
                    if v is None:
                        no_cache.append(c.coordinate)
                if isinstance(v, str) and v.startswith("#"):
                    errors.append(f"{c.coordinate}={v}")
                cells_lines.append(f"{c.coordinate}\t{f}\t{v if is_f else c.value!r}")
        (out / f"{safe(ws.title)}.cells.tsv").write_text("\n".join(cells_lines), encoding="utf-8")

        pat_lines = ["column\tcount\tpattern\texample_cells"]
        for col, pats in sorted(patterns.items(), key=lambda kv: column_index_from_string(kv[0])):
            for p, coords in sorted(pats.items(), key=lambda kv: -len(kv[1])):
                ex = ",".join(coords[:5]) + (" ..." if len(coords) > 5 else "")
                pat_lines.append(f"{col}\t{len(coords)}\t{p}\t{ex}")
        (out / f"{safe(ws.title)}.formulas.tsv").write_text("\n".join(pat_lines), encoding="utf-8")

        summary += [
            f"## {ws.title}",
            f"- Dimensi: {ws.dimensions}",
            f"- Merged cells: {len(ws.merged_cells.ranges)}",
            f"- Jumlah formula: {n_formula}",
            f"- Formula mengandung #REF!: {len(ref_errors)} {ref_errors[:20]}",
            f"- Nilai error (cache): {len(errors)} {errors[:20]}",
            f"- Formula tanpa nilai cache: {len(no_cache)} {no_cache[:20]}",
            f"- Grafik: {len(getattr(ws, '_charts', []))}",
            "",
        ]
    if wb_f.defined_names:
        summary.append("## Defined names")
        for name, dn in wb_f.defined_names.items():
            summary.append(f"- {name}: {dn.attr_text}")
    (out / "summary.md").write_text("\n".join(summary), encoding="utf-8")
    print(f"Selesai. Lihat {out / 'summary.md'}")


if __name__ == "__main__":
    main()
