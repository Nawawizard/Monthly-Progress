"""Akses data (CRUD) + audit log + validasi saat simpan."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterator

from . import engine
from .engine import ACTUAL, FORECAST, Calculator, Item, ProrateEntry, StageEntry, ValidationError
from .periods import Period
from .stages import STAGES_BY_CODE
from .validation import check_date_in_period, cumulative_drop_warnings, stage_order_warnings


@dataclass
class SaveResult:
    warnings: list[str] = field(default_factory=list)


def _period_from_key(key: int) -> Period:
    return Period(key // 100, key % 100)


def parse_fraction(text: str) -> tuple[float, str | None]:
    """Terima '0.15', '15%', '14/95' atau '14/95*100%' sederhana -> (fraksi, ekspresi)."""
    s = text.strip().replace(",", ".")
    if not s:
        raise ValueError("Nilai kosong")
    expr = None
    if s.endswith("%"):
        val = float(s[:-1]) / 100
    elif "/" in s:
        a, b = s.split("/", 1)
        val = float(a) / float(b)
        expr = s
    else:
        val = float(s)
        if val > 1:  # dianggap persen, mis. "15" -> 15%
            val /= 100
    return val, expr


class Repository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    # ------------------------------------------------------------------ util
    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """Transaksi; rollback otomatis bila terjadi error."""
        if self.conn.in_transaction:
            sp = "sp_nested"
            self.conn.execute(f"SAVEPOINT {sp}")
            try:
                yield self.conn
                self.conn.execute(f"RELEASE {sp}")
            except BaseException:
                self.conn.execute(f"ROLLBACK TO {sp}")
                self.conn.execute(f"RELEASE {sp}")
                raise
        else:
            self.conn.execute("BEGIN")
            try:
                yield self.conn
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise

    def audit(self, project_id: int | None, item_id: int | None, action: str,
              old: Any = None, new: Any = None) -> None:
        enc = lambda v: None if v is None else json.dumps(v, default=str, ensure_ascii=False)
        self.conn.execute(
            "INSERT INTO audit_logs(project_id, work_item_id, action, old_value, new_value) "
            "VALUES (?,?,?,?,?)", (project_id, item_id, action, enc(old), enc(new)))

    # --------------------------------------------------------------- project
    def create_project(self, **fields: Any) -> int:
        cols = ", ".join(fields)
        q = ", ".join("?" * len(fields))
        with self.tx():
            cur = self.conn.execute(f"INSERT INTO projects({cols}) VALUES ({q})", tuple(fields.values()))
            pid = cur.lastrowid
            self.audit(pid, None, "create_project", None, fields)
        return pid

    def update_project(self, project_id: int, **fields: Any) -> None:
        old = dict(self.project(project_id))
        sets = ", ".join(f"{k}=?" for k in fields)
        with self.tx():
            self.conn.execute(
                f"UPDATE projects SET {sets}, updated_at=datetime('now','localtime') WHERE id=?",
                (*fields.values(), project_id))
            self.audit(project_id, None, "update_project", {k: old.get(k) for k in fields}, fields)

    def projects(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM projects ORDER BY id").fetchall()

    def project(self, project_id: int) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if row is None:
            raise KeyError(project_id)
        return row

    def delete_project(self, project_id: int) -> None:
        with self.tx():
            self.conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
            self.audit(project_id, None, "delete_project")

    # ------------------------------------------------------------ work items
    def add_work_item(self, project_id: int, **fields: Any) -> int:
        fields["project_id"] = project_id
        if "sequence" not in fields:
            fields["sequence"] = (self.conn.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM work_items WHERE project_id=?",
                (project_id,)).fetchone()[0])
        cols = ", ".join(fields)
        q = ", ".join("?" * len(fields))
        cur = self.conn.execute(f"INSERT INTO work_items({cols}) VALUES ({q})", tuple(fields.values()))
        return cur.lastrowid

    def work_items(self, project_id: int, kinds: tuple[str, ...] | None = None) -> list[sqlite3.Row]:
        q = "SELECT * FROM work_items WHERE project_id=?"
        args: list[Any] = [project_id]
        if kinds:
            q += f" AND kind IN ({','.join('?' * len(kinds))})"
            args += kinds
        return self.conn.execute(q + " ORDER BY sequence", args).fetchall()

    def work_item(self, item_id: int) -> sqlite3.Row:
        return self.conn.execute("SELECT * FROM work_items WHERE id=?", (item_id,)).fetchone()

    def update_weights(self, item_id: int, material: float, service: float) -> None:
        it = self.work_item(item_id)
        if material < 0 or service < 0:
            raise ValidationError("Bobot tidak boleh negatif.")
        with self.tx():
            self.conn.execute("UPDATE work_items SET material_weight=?, service_weight=? WHERE id=?",
                              (material, service, item_id))
            self.audit(it["project_id"], item_id, "update_weights",
                       [it["material_weight"], it["service_weight"]], [material, service])

    def weight_totals(self, project_id: int) -> tuple[float, float]:
        r = self.conn.execute(
            "SELECT COALESCE(SUM(material_weight),0), COALESCE(SUM(service_weight),0) "
            "FROM work_items WHERE project_id=? AND kind='item'", (project_id,)).fetchone()
        return r[0], r[1]

    # --------------------------------------------------------------- periods
    def periods(self, project_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM periods WHERE project_id=? ORDER BY period_key", (project_id,)).fetchall()

    def period(self, period_id: int) -> sqlite3.Row:
        return self.conn.execute("SELECT * FROM periods WHERE id=?", (period_id,)).fetchone()

    def period_by_key(self, project_id: int, key: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM periods WHERE project_id=? AND period_key=?",
                                 (project_id, key)).fetchone()

    def add_period(self, project_id: int, period: Period, status: str = ACTUAL) -> int:
        key = period.year * 100 + period.month
        if self.period_by_key(project_id, key):
            raise ValidationError(f"Periode {period.label} sudah ada.")
        with self.tx():
            cur = self.conn.execute(
                "INSERT INTO periods(project_id, period_key, period_label, start_date, end_date, status) "
                "VALUES (?,?,?,?,?,?)",
                (project_id, key, period.label, period.start_date.isoformat(),
                 period.end_date.isoformat(), status))
            self.audit(project_id, None, "add_period", None, {"period": period.label, "status": status})
        return cur.lastrowid

    def add_next_period(self, project_id: int, status: str = FORECAST) -> int:
        """Tombol '+ Tambah Periode': periode berikutnya setelah periode terakhir.
        Tidak membuat data realisasi baru; kumulatif dibawa dari histori."""
        ps = self.periods(project_id)
        if ps:
            nxt = _period_from_key(ps[-1]["period_key"]).next()
        else:
            nxt = Period.for_date(date.today())
        return self.add_period(project_id, nxt, status)

    def set_period_status(self, period_id: int, status: str, promote_forecast: bool = True) -> None:
        """Ubah status periode. Saat Forecast -> Actual, entri forecast periode tsb
        dapat dipromosikan menjadi actual (bila belum ada entri actual)."""
        p = self.period(period_id)
        with self.tx():
            if p["status"] == FORECAST and status == ACTUAL and promote_forecast:
                self.conn.execute(
                    "UPDATE OR IGNORE stage_entries SET data_type='actual', updated_at=datetime('now','localtime') "
                    "WHERE report_period_id=? AND data_type='forecast'", (period_id,))
                self.conn.execute("DELETE FROM stage_entries WHERE report_period_id=? AND data_type='forecast'",
                                  (period_id,))
                self.conn.execute(
                    "UPDATE OR IGNORE prorate_entries SET data_type='actual', updated_at=datetime('now','localtime') "
                    "WHERE period_id=? AND data_type='forecast'", (period_id,))
                self.conn.execute("DELETE FROM prorate_entries WHERE period_id=? AND data_type='forecast'",
                                  (period_id,))
            self.conn.execute("UPDATE periods SET status=? WHERE id=?", (status, period_id))
            self.audit(p["project_id"], None, "set_period_status",
                       {"period": p["period_label"], "status": p["status"]},
                       {"period": p["period_label"], "status": status})

    def set_period_locked(self, period_id: int, locked: bool) -> None:
        p = self.period(period_id)
        with self.tx():
            self.conn.execute("UPDATE periods SET is_locked=? WHERE id=?", (int(locked), period_id))
            self.audit(p["project_id"], None, "lock_period" if locked else "unlock_period",
                       None, p["period_label"])

    def delete_period(self, period_id: int) -> None:
        """Hapus periode (beserta entri yang dilaporkan di periode tsb)."""
        p = self.period(period_id)
        with self.tx():
            self.conn.execute("DELETE FROM periods WHERE id=?", (period_id,))
            self.audit(p["project_id"], None, "delete_period", p["period_label"], None)

    # ------------------------------------------------------------ calculator
    def calculator(self, project_id: int, item_ids: set[int] | None = None) -> Calculator:
        items = [
            Item(r["id"], r["material_weight"], r["service_weight"], r["group_id"])
            for r in self.work_items(project_id, ("item",))
            if item_ids is None or r["id"] in item_ids
        ]
        stage_rows = self.conn.execute(
            "SELECT s.work_item_id, s.stage_code, p.period_key, s.data_type FROM stage_entries s "
            "JOIN periods p ON p.id = s.report_period_id WHERE s.project_id=?", (project_id,)).fetchall()
        pr_rows = self.conn.execute(
            "SELECT r.work_item_id, p.period_key, r.fraction, r.data_type FROM prorate_entries r "
            "JOIN periods p ON p.id = r.period_id WHERE r.project_id=?", (project_id,)).fetchall()
        ids = {i.id for i in items}
        return Calculator(
            items,
            [StageEntry(*r) for r in stage_rows if r[0] in ids],
            [ProrateEntry(*r) for r in pr_rows if r[0] in ids],
            {r["period_key"]: r["status"] for r in self.periods(project_id)},
        )

    def _validate_item(self, project_id: int, item_id: int) -> list[str]:
        """Validasi item di semua periode setelah perubahan. Raise bila harus diblokir."""
        calc = self.calculator(project_id, {item_id})
        it = calc.items[item_id]
        for k in calc.period_keys:
            for series in {calc.series_for(k), ACTUAL}:
                engine.validate_item_state(it, calc.stages_at(item_id, k, series),
                                           calc.prorate_at(item_id, k, series))
        return cumulative_drop_warnings(calc, item_id)

    # ---------------------------------------------------------- stage dates
    def stage_entries(self, item_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT s.*, p.period_key, p.period_label FROM stage_entries s "
            "JOIN periods p ON p.id = s.report_period_id WHERE work_item_id=?", (item_id,)).fetchall()

    def stage_dates(self, item_id: int, data_type: str = ACTUAL) -> dict[str, date]:
        return {r["stage_code"]: date.fromisoformat(r["stage_date"])
                for r in self.stage_entries(item_id) if r["data_type"] == data_type}

    def set_stage_date(self, item_id: int, stage_code: str, stage_date: date | None,
                       report_period_id: int, data_type: str = ACTUAL,
                       allow_locked: bool = False) -> SaveResult:
        """Simpan/ubah/hapus (stage_date=None) tanggal tahap."""
        if stage_code not in STAGES_BY_CODE:
            raise ValueError(f"Tahap tidak dikenal: {stage_code}")
        it = self.work_item(item_id)
        if it is None or it["kind"] != "item":
            raise ValidationError("Hanya item berbobot yang dapat diisi progres.")
        period = self.period(report_period_id)
        self._check_lock(period, allow_locked)
        stage = STAGES_BY_CODE[stage_code]
        res = SaveResult()
        weight = it["material_weight"] if stage.category == "material" else it["service_weight"]
        if stage_date is not None and weight == 0:
            res.warnings.append(f"Bobot {stage.category == 'material' and 'Material' or 'Jasa'} item ini 0; "
                                "tanggal tidak menambah realisasi.")
        old = self.conn.execute(
            "SELECT stage_date, report_period_id FROM stage_entries WHERE work_item_id=? AND stage_code=? "
            "AND data_type=?", (item_id, stage_code, data_type)).fetchone()
        with self.tx():
            if stage_date is None:
                self.conn.execute("DELETE FROM stage_entries WHERE work_item_id=? AND stage_code=? AND data_type=?",
                                  (item_id, stage_code, data_type))
            else:
                self.conn.execute(
                    "INSERT INTO stage_entries(project_id, work_item_id, stage_code, stage_date, report_period_id, data_type) "
                    "VALUES (?,?,?,?,?,?) ON CONFLICT(work_item_id, stage_code, data_type) DO UPDATE SET "
                    "stage_date=excluded.stage_date, report_period_id=excluded.report_period_id, "
                    "updated_at=datetime('now','localtime')",
                    (it["project_id"], item_id, stage_code, stage_date.isoformat(), report_period_id, data_type))
            res.warnings += self._validate_item(it["project_id"], item_id)
            self.audit(it["project_id"], item_id, f"stage:{stage_code}:{data_type}",
                       dict(old) if old else None,
                       {"stage_date": stage_date, "report_period": period["period_label"]} if stage_date else None)
        if stage_date is not None:
            w = check_date_in_period(stage_date, _period_from_key(period["period_key"]))
            if w:
                res.warnings.insert(0, w)
            res.warnings += stage_order_warnings(self.stage_dates(item_id, data_type))
        return res

    # --------------------------------------------------------------- prorate
    def prorate_entries(self, item_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT r.*, p.period_key, p.period_label FROM prorate_entries r JOIN periods p ON p.id=r.period_id "
            "WHERE work_item_id=? ORDER BY p.period_key", (item_id,)).fetchall()

    def set_prorate(self, item_id: int, period_id: int, fraction: float | None,
                    expression: str | None = None, data_type: str = ACTUAL,
                    allow_locked: bool = False) -> SaveResult:
        """Simpan Prorate periode tsb (fraction=None menghapus entri periode ini,
        sehingga nilai periode sebelumnya berlaku kembali; 0 = prorate dihentikan)."""
        it = self.work_item(item_id)
        if it is None or it["kind"] != "item":
            raise ValidationError("Hanya item berbobot yang dapat diisi progres.")
        if fraction is not None and (fraction < 0 or fraction > 1 + 1e-9):
            raise ValidationError("Prorate harus antara 0% dan 100%.")
        period = self.period(period_id)
        self._check_lock(period, allow_locked)
        res = SaveResult()
        if fraction and it["service_weight"] == 0:
            raise ValidationError("Item tidak memiliki bobot Jasa; Prorate tidak dapat diisi.")
        old = self.conn.execute(
            "SELECT fraction, expression FROM prorate_entries WHERE work_item_id=? AND period_id=? AND data_type=?",
            (item_id, period_id, data_type)).fetchone()
        with self.tx():
            if fraction is None:
                self.conn.execute("DELETE FROM prorate_entries WHERE work_item_id=? AND period_id=? AND data_type=?",
                                  (item_id, period_id, data_type))
            else:
                self.conn.execute(
                    "INSERT INTO prorate_entries(project_id, work_item_id, period_id, fraction, expression, data_type) "
                    "VALUES (?,?,?,?,?,?) ON CONFLICT(work_item_id, period_id, data_type) DO UPDATE SET "
                    "fraction=excluded.fraction, expression=excluded.expression, updated_at=datetime('now','localtime')",
                    (it["project_id"], item_id, period_id, fraction, expression, data_type))
            res.warnings += self._validate_item(it["project_id"], item_id)
            self.audit(it["project_id"], item_id, f"prorate:{data_type}",
                       dict(old) if old else None,
                       {"fraction": fraction, "expression": expression, "period": period["period_label"]}
                       if fraction is not None else None)
        return res

    def _check_lock(self, period: sqlite3.Row, allow_locked: bool) -> None:
        if period["is_locked"] and not allow_locked:
            raise PermissionError(f"Periode {period['period_label']} terkunci.")

    # ----------------------------------------------------------------- plans
    def set_plans(self, project_id: int, plans: dict[int, float]) -> None:
        with self.tx():
            self.conn.execute("DELETE FROM monthly_plans WHERE project_id=?", (project_id,))
            cum = 0.0
            for key in sorted(plans):
                cum += plans[key]
                self.conn.execute(
                    "INSERT INTO monthly_plans(project_id, period_key, month, planned_progress, planned_cumulative) "
                    "VALUES (?,?,?,?,?)", (project_id, key, _period_from_key(key).label, plans[key], cum))
            self.audit(project_id, None, "set_plans", None, {str(k): v for k, v in plans.items()})

    def plans(self, project_id: int) -> dict[int, float]:
        return {r["period_key"]: r["planned_progress"] for r in self.conn.execute(
            "SELECT * FROM monthly_plans WHERE project_id=? ORDER BY period_key", (project_id,))}

    # ----------------------------------------------------------------- audit
    def history(self, item_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM audit_logs WHERE work_item_id=? ORDER BY id DESC", (item_id,)).fetchall()

    def project_history(self, project_id: int, limit: int = 500) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT a.*, w.item_number, w.description FROM audit_logs a LEFT JOIN work_items w ON w.id=a.work_item_id "
            "WHERE a.project_id=? ORDER BY a.id DESC LIMIT ?", (project_id, limit)).fetchall()

    def import_logs(self, project_id: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM import_logs WHERE project_id=? ORDER BY id", (project_id,)).fetchall()
