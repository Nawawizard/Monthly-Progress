# Project Progress Monitor

Aplikasi desktop Windows (offline) untuk monitoring progres bulanan proyek konstruksi: input tanggal tahapan
dan Prorate, rekap Progress Monitoring, Kurva S dinamis, impor/ekspor Excel, backup/restore.
Database lokal SQLite (`data/monitoring.db`). Excel hanya untuk impor & ekspor.

- Panduan pengguna: [`docs/PANDUAN_PENGGUNA.md`](docs/PANDUAN_PENGGUNA.md)
- Pemetaan workbook & formula: [`docs/WORKBOOK_MAPPING.md`](docs/WORKBOOK_MAPPING.md)

## Status

| Tahap | Status |
|---|---|
| 1. Analisis workbook | selesai: `docs/WORKBOOK_MAPPING.md` |
| 2. Database + mesin perhitungan | selesai: `db.py`, `engine.py`, `repository.py` |
| 3. Impor + rekonsiliasi | selesai: 10.803 nilai cocok dengan Excel (selisih maks. 1e-15) |
| 4. UI desktop | selesai: Dashboard, Input Progres, Progress Monitoring, Proyek & Periode, Riwayat |
| 5. Kurva S | selesai: rencana / aktual / proyeksi / deviasi, grafik interaktif |
| 6. Ekspor Excel | selesai: formula hidup + grafik Excel; dihitung ulang LibreOffice tanpa selisih |
| 7. Finalisasi | selesai: backup otomatis, PyInstaller, workflow build Windows, panduan |

## Struktur

```
src/progress_monitor/
  periods.py      periode 26–25
  stages.py       tahap & bobot (PO..Comm, Preparation..Finishing, Prorate)
  engine.py       perhitungan murni (item, kumulatif, Progress Monitoring, Kurva S)
  db.py           skema SQLite, backup/restore
  repository.py   CRUD + validasi + audit log
  validation.py   peringatan (di luar periode, urutan tahap, kumulatif turun)
  importer.py     impor workbook (read-only) + import log
  reconcile.py    rekonsiliasi engine vs nilai cache Excel
  reports.py      tabel laporan untuk UI & ekspor
  exporter.py     ekspor Excel (XlsxWriter)
  ui/             PySide6
tools/            analyze_workbook.py, import_and_reconcile.py
packaging/        PyInstaller spec, build_windows.bat, run_dev.bat
```

## Pengembangan

```bash
pip install -r requirements-dev.txt
python run_app.py                      # jalankan aplikasi
pytest                                 # 52 test (butuh workbook di reference/ untuk test integrasi)
python tools/import_and_reconcile.py "reference/<workbook>.xlsx"
```

Workbook referensi diletakkan di `reference/` dan **tidak di-commit** (`.gitignore`), karena berisi data proyek.
Tanpa file ini, test integrasi dilewati.

## Build Windows

- Di Windows: `packaging\build_windows.bat`. Hasilnya `dist\ProjectProgressMonitor\ProjectProgressMonitor.exe`.
- Atau lewat GitHub Actions: workflow **Build Windows app** (jalankan manual / tag `v*`), unduh artifact
  `ProjectProgressMonitor-windows`. Catatan: test integrasi dilewati di CI karena workbook tidak di-commit.
