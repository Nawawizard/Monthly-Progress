"""Impor workbook referensi ke database (READ-ONLY terhadap file sumber).

Workbook dibuka dua kali (formula & nilai cache, data_only=True). File TIDAK PERNAH
disimpan ulang. Semua temuan dicatat di tabel import_logs.
"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string

from .engine import ACTUAL, FORECAST
from .periods import Period
from .repository import Repository
from .stages import DATE_STAGES, PRORATE_CALC_COL, PRORATE_COL
from .xlutil import to_relative

MONTH_SHEET_RE = re.compile(r"^Prog\s+(\S+)\s+(\d{4})$")
GROUP_CODE_RE = re.compile(r"^(I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII|XIII|XIV|XV)$")
HEADER_CODE_RE = re.compile(r"^[A-Z]\d*(\.\d+)*$")

FIRST_ROW = 12
PM_SHEET = "Progress Monitoring"
CURVE_SHEET = "Kurva S (Bulanan)"

# Formula yang diharapkan per kolom realisasi (bentuk R1C1 relatif)
EXPECTED = {
    **{s.calc_col: "=IF(R[0]C[-12]>0,R[0]C10*R8C[-12],0)" for s in DATE_STAGES if s.category == "material"},
    **{s.calc_col: "=IF(R[0]C[-13]>0,R[0]C11*R8C[-13],0)" for s in DATE_STAGES if s.category == "service"},
    PRORATE_CALC_COL: "=IF(R[0]C[-13]>0,R[0]C11*R[0]C26,0)",
    "AI": "=SUM(R[0]C[-6]:R[0]C[-1])",
    "AO": "=SUM(R[0]C[-5]:R[0]C[-1])",
    "AP": "=R[0]C[-7]+R[0]C[-1]",
    "L": "=SUM(R[0]C[-2]:R[0]C[-1])",
}


@dataclass
class ImportResult:
    project_id: int
    logs: list[tuple[str, str, str]] = field(default_factory=list)  # (level, category, message)
    item_rows: dict[int, int] = field(default_factory=dict)          # source_row -> item_id
    period_ids: dict[int, int] = field(default_factory=dict)         # period_key -> period_id
    sheet_of_period: dict[int, str] = field(default_factory=dict)

    def log(self, level: str, category: str, message: str) -> None:
        self.logs.append((level, category, message))

    def count(self, level: str) -> int:
        return sum(1 for l in self.logs if l[0] == level)


def _text(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _num(v: Any) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def _present(v: Any) -> bool:
    """Replikasi uji Excel `cell > 0` (teks juga dianggap > 0)."""
    if v is None:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v > 0
    if isinstance(v, (datetime, date)):
        return True
    return bool(str(v).strip())


def _as_date(v: Any) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


def _header_level(code: str) -> int:
    lvl = 1 + code.count(".")
    if re.match(r"^[A-Z]\d+", code):
        lvl += 1
    return lvl


def load_workbooks(path: str | Path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wf = load_workbook(path, data_only=False)
        wv = load_workbook(path, data_only=True)
    return wf, wv


def month_sheets(wb) -> list[tuple[Period, str]]:
    out = []
    for name in wb.sheetnames:
        m = MONTH_SHEET_RE.match(name.strip())
        if m:
            try:
                out.append((Period.parse_label(f"{m.group(1)} {m.group(2)}"), name))
            except ValueError:
                pass
    return sorted(out)


def import_workbook(repo: Repository, path: str | Path, today: date | None = None,
                    forecast_keys: set[int] | None = None) -> ImportResult:
    """Impor workbook ke proyek baru.

    Status periode: `forecast_keys` bila diberikan; jika tidak, periode yang dimulai
    setelah `today` = Forecast, lainnya Actual.
    """
    path = Path(path)
    today = today or date.today()
    wf, wv = load_workbooks(path)
    sheets = month_sheets(wf)
    if not sheets:
        raise ValueError("Tidak ditemukan sheet 'Prog <Bulan> <Tahun>' pada workbook.")

    pm = wv[PM_SHEET] if PM_SHEET in wv.sheetnames else None
    cs = wv[CURVE_SHEET] if CURVE_SHEET in wv.sheetnames else None
    base_v = wv[sheets[0][1]]

    def info(ws, label):
        if ws is None:
            return None
        for r in range(1, 12):
            if _text(ws.cell(r, 3).value) == label:
                return _text(ws.cell(r, 6).value)
        return None

    contractor = None
    if cs is not None:
        for row in cs.iter_rows(min_row=600, max_row=cs.max_row):
            for c in row:
                if _text(c.value) == "Kontraktor Pelaksana,":
                    contractor = _text(cs.cell(c.row + 1, c.column).value)
    with repo.tx():
        pid = repo.create_project(
            project_name=info(pm, "Pekerjaan") or info(base_v, "Pekerjaan") or path.stem,
            location=info(pm, "Lokasi"),
            project_owner=info(pm, "Project Owner"),
            contractor=contractor,
            contract_number=(info(cs, "No. Kontrak") or "").replace("No. ", "") or None,
            duration=info(cs, "Jangka Waktu"),
            source_file=path.name,
        )
        res = ImportResult(pid)
        res.log("INFO", "file", f"Membaca {path.name} (read-only, file sumber tidak diubah).")
        _import_structure(repo, res, wf, wv, sheets)
        _import_periods(repo, res, sheets, today, forecast_keys)
        _import_progress(repo, res, wf, wv, sheets)
        _import_plans(repo, res, wf, wv)
        _check_other_sheets(res, wf, wv)
        for lvl, cat, msg in res.logs:
            repo.conn.execute("INSERT INTO import_logs(project_id, level, category, message) VALUES (?,?,?,?)",
                              (pid, lvl, cat, msg))
    return res


# ---------------------------------------------------------------------------
def _total_row(ws) -> int:
    for r in range(FIRST_ROW, ws.max_row + 1):
        if _text(ws.cell(r, 4).value) == "Total":
            return r
    raise ValueError(f"Baris 'Total' tidak ditemukan di sheet {ws.title}")


def _import_structure(repo, res, wf, wv, sheets):
    sname = sheets[0][1]
    f, v = wf[sname], wv[sname]
    total = _total_row(v)
    seq = 0
    group_id = None
    stack: list[tuple[int, int]] = []  # (level, id) header stack
    last_item = None
    n_items = 0
    for r in range(FIRST_ROW, total):
        code = _text(v.cell(r, 3).value)
        desc = _text(v.cell(r, 4).value)
        spec = _text(v.cell(r, 7).value)
        unit = _text(v[f"I{r}"].value)
        lf = f[f"L{r}"].value
        if code is None and desc is None:
            continue
        seq += 1
        is_formula = isinstance(lf, str) and lf.startswith("=")
        rel = to_relative(lf, r, 12) if is_formula else None
        if is_formula and rel != EXPECTED["L"] and lf.upper().startswith("=SUM(L"):
            kind = "group"
        elif is_formula and rel == EXPECTED["L"]:
            kind = "item"
        elif code and GROUP_CODE_RE.match(code) and not is_formula:
            kind = "group"
        elif code and HEADER_CODE_RE.match(code):
            kind = "header"
        else:
            kind = "note"
        if kind == "group":
            iid = repo.add_work_item(res.project_id, kind="group", item_number=code, description=desc,
                                     sequence=seq, source_row=r)
            group_id, stack, last_item = iid, [], None
            continue
        if kind == "header":
            lvl = _header_level(code)
            while stack and stack[-1][0] >= lvl:
                stack.pop()
            parent = stack[-1][1] if stack else group_id
            iid = repo.add_work_item(res.project_id, kind="header", item_number=code, description=desc,
                                     parent_id=parent, group_id=group_id, sequence=seq, source_row=r)
            stack.append((lvl, iid))
            last_item = None
            continue
        parent = stack[-1][1] if stack else group_id
        if kind == "item":
            J, K = v[f"J{r}"].value, v[f"K{r}"].value
            for col, val in (("J", J), ("K", K)):
                if val is not None and not isinstance(val, (int, float)):
                    res.log("WARN", "bobot", f"Baris {r} kolom {col} bukan angka: {val!r}; dianggap 0.")
            mw, sw = _num(J), _num(K)
            if mw == 0 and sw == 0:
                res.log("WARN", "bobot", f"Baris {r} ({code} {desc[:40] if desc else ''}) memiliki bobot 0.")
            iid = repo.add_work_item(res.project_id, kind="item", item_number=code, description=desc,
                                     specification=spec, unit=unit, material_weight=mw, service_weight=sw,
                                     parent_id=parent, group_id=group_id, sequence=seq, source_row=r)
            res.item_rows[r] = iid
            last_item = iid
            n_items += 1
        else:
            repo.add_work_item(res.project_id, kind="note", item_number=code, description=desc,
                               specification=spec, unit=unit, parent_id=last_item or parent,
                               group_id=group_id, sequence=seq, source_row=r)
    res.log("INFO", "struktur", f"{n_items} item berbobot, {seq} baris uraian diimpor dari {sname}.")

    # konsistensi struktur antar sheet bulanan
    for _, sn in sheets[1:]:
        o = wv[sn]
        diffs = [r for r in range(FIRST_ROW, total + 1)
                 if any(o.cell(r, c).value != v.cell(r, c).value for c in (3, 4, 10, 11))]
        if diffs:
            res.log("WARN", "struktur", f"Sheet {sn} berbeda struktur/bobot dengan {sname} pada baris {diffs[:20]}")
    # rekonsiliasi bobot
    mw, sw = repo.weight_totals(res.project_id)
    J, K = _num(v[f"J{total}"].value), _num(v[f"K{total}"].value)
    lvl = "INFO" if abs(mw - J) < 1e-9 and abs(sw - K) < 1e-9 else "ERROR"
    res.log(lvl, "bobot", f"Total bobot: Material {mw:.12f} (Excel {J:.12f}), Jasa {sw:.12f} (Excel {K:.12f}), "
                          f"Total {mw + sw:.12f}.")
    # rekonsiliasi bobot per grup
    for g in repo.work_items(res.project_id, ("group",)):
        s = repo.conn.execute("SELECT SUM(material_weight+service_weight) FROM work_items WHERE group_id=? AND kind='item'",
                              (g["id"],)).fetchone()[0] or 0
        ex = _num(v[f"L{g['source_row']}"].value)
        if abs(s - ex) > 1e-12:
            res.log("WARN", "bobot", f"Grup {g['item_number']} jumlah item {s:.12f} != Excel {ex:.12f} "
                                     f"(rumus {f[f'L{g['source_row']}'].value}).")
    # anomali formula per item
    mat_cols = {s.calc_col for s in DATE_STAGES if s.category == "material"} | {"AI"}
    svc_cols = {s.calc_col for s in DATE_STAGES if s.category == "service"} | {PRORATE_CALC_COL, "AO"}
    blank_ok = 0
    for r in res.item_rows:
        J, K = _num(v[f"J{r}"].value), _num(v[f"K{r}"].value)
        for col, exp in EXPECTED.items():
            fv = f[f"{col}{r}"].value
            if fv is None and ((col in mat_cols and J == 0) or (col in svc_cols and K == 0)):
                blank_ok += 1  # sisi tanpa bobot memang dikosongkan di workbook
                continue
            if not (isinstance(fv, str) and fv.startswith("=")):
                res.log("WARN", "formula", f"{sname}!{col}{r} bukan formula (nilai {fv!r}).")
            elif to_relative(fv, r, column_index_from_string(col)) != exp:
                res.log("WARN", "formula", f"{sname}!{col}{r} menyimpang dari pola kolom: {fv} "
                                           "(aplikasi memakai rumus standar kolom).")
    if blank_ok:
        res.log("INFO", "formula", f"{blank_ok} sel realisasi kosong pada sisi berbobot 0 (wajar, bernilai 0).")


def _import_periods(repo, res, sheets, today, forecast_keys):
    for period, sn in sheets:
        key = period.year * 100 + period.month
        if forecast_keys is not None:
            status = FORECAST if key in forecast_keys else ACTUAL
        else:
            status = FORECAST if period.start_date > today else ACTUAL
        res.period_ids[key] = repo.add_period(res.project_id, period, status)
        res.sheet_of_period[key] = sn
        res.log("INFO", "periode", f"{sn} -> periode {period.label} "
                                   f"({period.start_date:%d-%m-%Y} s/d {period.end_date:%d-%m-%Y}), status {status}.")


def _import_progress(repo, res, wf, wv, sheets):
    conn = repo.conn
    statuses = {r["period_key"]: r["status"] for r in repo.periods(res.project_id)}
    keys = sorted(res.period_ids)
    n_stage = n_pr = 0
    for row, iid in res.item_rows.items():
        # --- tanggal tahap
        for st in DATE_STAGES:
            actual_seen = None  # (period_key, value)
            for key in keys:
                sn = res.sheet_of_period[key]
                val = wv[sn][f"{st.excel_col}{row}"].value
                pres = _present(val)
                if statuses[key] == ACTUAL:
                    if pres and actual_seen is None:
                        actual_seen = (key, val)
                    elif pres and actual_seen is not None and val != actual_seen[1]:
                        res.log("WARN", "tahap", f"{sn}!{st.excel_col}{row}: nilai berubah dari {actual_seen[1]!r} "
                                                 f"menjadi {val!r}; dipakai nilai terbaru.")
                        actual_seen = (actual_seen[0], val)
                    elif not pres and actual_seen is not None:
                        res.log("WARN", "tahap", f"{sn}!{st.excel_col}{row}: tahap {st.label} terisi di periode "
                                                 "sebelumnya tetapi kosong di sheet ini; histori dipertahankan.")
                else:
                    if pres and actual_seen is None:
                        _insert_stage(conn, res, iid, st, val, key, FORECAST, sn, row)
                        n_stage += 1
                        break
            if actual_seen is not None:
                key, val = actual_seen
                _insert_stage(conn, res, iid, st, val, key, ACTUAL, res.sheet_of_period[key], row)
                n_stage += 1
        # --- prorate
        carried = {ACTUAL: 0.0}
        for key in keys:
            sn = res.sheet_of_period[key]
            cell = wv[sn][f"{PRORATE_COL}{row}"].value
            fcell = wf[sn][f"{PRORATE_COL}{row}"].value
            val = _num(cell) if _present(cell) else 0.0
            if cell is not None and not isinstance(cell, (int, float)):
                res.log("WARN", "prorate", f"{sn}!{PRORATE_COL}{row} bukan angka ({cell!r}); dianggap 0.")
                val = 0.0
            expr = fcell[1:] if isinstance(fcell, str) and fcell.startswith("=") else None
            if val > 1:
                res.log("ERROR", "prorate", f"{sn}!{PRORATE_COL}{row} = {val} > 100%; dibatasi 100%.")
                val = 1.0
            dt = statuses[key]
            if abs(val - carried[ACTUAL]) > 1e-15:
                conn.execute(
                    "INSERT INTO prorate_entries(project_id, work_item_id, period_id, fraction, expression, data_type) "
                    "VALUES (?,?,?,?,?,?)", (res.project_id, iid, res.period_ids[key], val, expr, dt))
                n_pr += 1
                if dt == ACTUAL:
                    carried[ACTUAL] = val
            if dt == ACTUAL:
                carried[ACTUAL] = val
    res.log("INFO", "progres", f"{n_stage} tanggal tahap dan {n_pr} entri Prorate diimpor.")


def _insert_stage(conn, res, iid, st, val, key, dt, sn, row):
    d = _as_date(val)
    if d is None:
        p = Period(key // 100, key % 100)
        d = p.end_date
        res.log("WARN", "tahap", f"{sn}!{st.excel_col}{row} berisi {val!r} (bukan tanggal); "
                                 f"dicatat sebagai {d:%d-%m-%Y}.")
    p = Period(key // 100, key % 100)
    if not p.contains(d):
        res.log("WARN", "periode", f"{sn}!{st.excel_col}{row}: tanggal {d:%d-%m-%Y} di luar periode {p.label}; "
                                   f"tetap dihitung di {p.label} sesuai workbook.")
    conn.execute(
        "INSERT INTO stage_entries(project_id, work_item_id, stage_code, stage_date, report_period_id, data_type) "
        "VALUES (?,?,?,?,?,?)", (res.project_id, iid, st.code, d.isoformat(), res.period_ids[key], dt))


def _import_plans(repo, res, wf, wv):
    if CURVE_SHEET not in wv.sheetnames:
        res.log("WARN", "rencana", f"Sheet {CURVE_SHEET} tidak ada; rencana tidak diimpor.")
        return
    ws = wv[CURVE_SHEET]
    hdr_row = plan_row = None
    for r in range(1, ws.max_row + 1):
        if _text(ws.cell(r, 3).value) == "No" and _text(ws.cell(r, 4).value) == "Uraian Pekerjaan":
            hdr_row = hdr_row or r
        if (_text(ws.cell(r, 4).value) or "").lower().replace("progess", "progress") == "progress rencana bulanan":
            plan_row = r
    if not hdr_row or not plan_row:
        res.log("ERROR", "rencana", "Baris header tanggal / 'Progess Rencana Bulanan' tidak ditemukan.")
        return
    plans: dict[int, float] = {}
    for c in range(1, ws.max_column + 1):
        d = _as_date(ws.cell(hdr_row, c).value)
        if d is None:
            continue
        v = ws.cell(plan_row, c).value
        if v is None:
            res.log("WARN", "rencana", f"{CURVE_SHEET}!{ws.cell(plan_row, c).coordinate} tidak memiliki nilai cache.")
            continue
        plans[d.year * 100 + d.month] = float(v)
    # buang bulan nol sebelum rencana dimulai
    first = min((k for k, v in plans.items() if abs(v) > 1e-15), default=None)
    plans = {k: v for k, v in plans.items() if first is not None and k >= first}
    repo.set_plans(res.project_id, plans)
    total = sum(plans.values())
    res.log("INFO" if abs(total - 1) < 1e-9 else "WARN", "rencana",
            f"{len(plans)} bulan rencana diimpor ({min(plans) if plans else '-'}..{max(plans) if plans else '-'}), "
            f"total {total:.10f}.")


def _check_other_sheets(res, wf, wv):
    for name in wf.sheetnames:
        ws = wf[name]
        refs = sum(1 for row in ws.iter_rows() for c in row if isinstance(c.value, str) and "#REF!" in c.value)
        if refs:
            res.log("WARN", "referensi", f"Sheet '{name}' memiliki {refs} formula dengan #REF!; "
                                         "tidak dijadikan sumber data.")
    if CURVE_SHEET in wf.sheetnames:
        ws = wf[CURVE_SHEET]
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and re.search(r"[A-Z]+\d+%", c.value):
                    res.log("WARN", "formula", f"{CURVE_SHEET}!{c.coordinate} = {c.value}: '%' membagi nilai "
                                               "bulan lalu dengan 100 (progres bulanan aktual keliru). "
                                               "Aplikasi memakai Kumulatif ini - Kumulatif lalu.")
                    break
            else:
                continue
            break
    for dn in getattr(wf, "defined_names", {}).values() if hasattr(wf.defined_names, "values") else []:
        if "#REF!" in str(getattr(dn, "attr_text", "")):
            res.log("WARN", "referensi", f"Defined name '{dn.name}' merujuk #REF!.")
