"""CLI: impor workbook ke database baru lalu rekonsiliasi.

    python tools/import_and_reconcile.py <workbook.xlsx> [--db data/monitoring.db] [--today 2026-12-10]
"""
import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from progress_monitor.db import connect  # noqa: E402
from progress_monitor.importer import import_workbook  # noqa: E402
from progress_monitor.reconcile import reconcile  # noqa: E402
from progress_monitor.repository import Repository  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("workbook")
ap.add_argument("--db", default=":memory:")
ap.add_argument("--today", default=None)
a = ap.parse_args()
repo = Repository(connect(a.db))
res = import_workbook(repo, a.workbook, today=date.fromisoformat(a.today) if a.today else None)
for lvl, cat, msg in res.logs:
    print(f"[{lvl}] {cat}: {msg}")
rep = reconcile(repo, res.project_id, a.workbook)
print("\nREKONSILIASI:", rep.summary())
for d in rep.diffs[:50]:
    print(f"  {d.where}: app={d.app:.12f} excel={d.excel:.12f} delta={d.delta:.3e}")
for n in rep.notes[:50]:
    print("  note:", n)
