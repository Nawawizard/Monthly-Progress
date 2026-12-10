"""SQLite: skema, koneksi, backup & restore."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    project_name TEXT NOT NULL,
    location TEXT,
    project_owner TEXT,
    contractor TEXT,
    contract_number TEXT,
    start_date TEXT,
    end_date TEXT,
    duration TEXT,
    source_file TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- kind: group (I, II, ...), header (A, A.1, ...), item (berbobot), note (teks uraian)
CREATE TABLE IF NOT EXISTS work_items (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES work_items(id) ON DELETE SET NULL,
    group_id INTEGER REFERENCES work_items(id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('group','header','item','note')),
    item_number TEXT,
    description TEXT,
    specification TEXT,
    unit TEXT,
    material_weight REAL NOT NULL DEFAULT 0 CHECK (material_weight >= 0),
    service_weight REAL NOT NULL DEFAULT 0 CHECK (service_weight >= 0),
    total_weight REAL GENERATED ALWAYS AS (material_weight + service_weight) VIRTUAL,
    sequence INTEGER NOT NULL,
    source_row INTEGER,
    UNIQUE (project_id, sequence)
);
CREATE INDEX IF NOT EXISTS ix_items_project ON work_items(project_id, kind);

-- status: actual | forecast
CREATE TABLE IF NOT EXISTS periods (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    period_key INTEGER NOT NULL,
    period_label TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    period_type TEXT NOT NULL DEFAULT 'monthly',
    status TEXT NOT NULL CHECK (status IN ('actual','forecast')),
    is_locked INTEGER NOT NULL DEFAULT 0,
    UNIQUE (project_id, period_key)
);

-- Satu tanggal per (item, tahap, jenis data). report_period_id = periode laporan
-- tempat tanggal dicatat (lihat engine.py).
CREATE TABLE IF NOT EXISTS stage_entries (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    work_item_id INTEGER NOT NULL REFERENCES work_items(id) ON DELETE CASCADE,
    stage_code TEXT NOT NULL,
    stage_date TEXT NOT NULL,
    report_period_id INTEGER NOT NULL REFERENCES periods(id) ON DELETE CASCADE,
    data_type TEXT NOT NULL CHECK (data_type IN ('actual','forecast')),
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE (work_item_id, stage_code, data_type)
);

CREATE TABLE IF NOT EXISTS prorate_entries (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    work_item_id INTEGER NOT NULL REFERENCES work_items(id) ON DELETE CASCADE,
    period_id INTEGER NOT NULL REFERENCES periods(id) ON DELETE CASCADE,
    fraction REAL NOT NULL CHECK (fraction >= 0 AND fraction <= 1.0000001),
    expression TEXT,
    data_type TEXT NOT NULL CHECK (data_type IN ('actual','forecast')),
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE (work_item_id, period_id, data_type)
);

-- Rencana kontrak per bulan (Kurva S). period_key = yyyymm bulan rencana.
CREATE TABLE IF NOT EXISTS monthly_plans (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    period_key INTEGER NOT NULL,
    month TEXT NOT NULL,
    planned_progress REAL NOT NULL,
    planned_cumulative REAL NOT NULL,
    UNIQUE (project_id, period_key)
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY,
    project_id INTEGER,
    work_item_id INTEGER,
    action TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_audit_item ON audit_logs(work_item_id);

CREATE TABLE IF NOT EXISTS import_logs (
    id INTEGER PRIMARY KEY,
    project_id INTEGER,
    level TEXT NOT NULL,
    category TEXT NOT NULL,
    message TEXT NOT NULL,
    timestamp TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""


def default_db_path() -> Path:
    return Path("data") / "monitoring.db"


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) != ":memory:":
        # WAL + synchronous=NORMAL: tahan terhadap aplikasi tertutup mendadak
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)",
                 (str(SCHEMA_VERSION),))
    conn.commit()
    return conn


def backup(conn: sqlite3.Connection, dest: str | Path | None = None,
           backup_dir: str | Path = Path("data") / "backups") -> Path:
    """Backup konsisten menggunakan SQLite online backup API."""
    if dest is None:
        Path(backup_dir).mkdir(parents=True, exist_ok=True)
        dest = Path(backup_dir) / f"monitoring_{datetime.now():%Y%m%d_%H%M%S}.db"
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    target = sqlite3.connect(str(dest))
    with target:
        conn.backup(target)
    target.close()
    return dest


def restore(db_path: str | Path, source: str | Path) -> None:
    """Ganti database dengan file backup. Koneksi ke db_path harus sudah ditutup.
    Database lama disimpan sebagai *.before-restore."""
    source, db_path = Path(source), Path(db_path)
    check = sqlite3.connect(str(source))
    try:
        ok = check.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        check.close()
    if ok != "ok" or "work_items" not in tables:
        raise ValueError("File backup tidak valid atau bukan database monitoring.")
    if db_path.exists():
        shutil.copy2(db_path, db_path.with_suffix(".db.before-restore"))
    for suffix in ("-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        if p.exists():
            p.unlink()
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(db_path))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
