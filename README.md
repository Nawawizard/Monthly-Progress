# Project Progress Monitor

Aplikasi desktop Windows (offline) untuk monitoring progres bulanan proyek konstruksi:
input tanggal tahapan, rekap Progress Monitoring, Kurva S, impor/ekspor Excel.
Database lokal: SQLite (`data/monitoring.db`). Excel hanya untuk impor/ekspor.

## Status

| Tahap | Status |
|---|---|
| 0. Kerangka proyek + modul periode 26–25 | selesai (`src/progress_monitor/periods.py`) |
| 1. Analisis workbook → `WORKBOOK_MAPPING.md` | **menunggu file workbook referensi** |
| 2–7 | belum dimulai |

## Pengembangan

```bash
pip install -e .[dev]
pytest
# Analisis workbook referensi (read-only):
python tools/analyze_workbook.py "reference/<workbook>.xlsx" --out analysis_out
```

Letakkan workbook referensi di folder `reference/`.
