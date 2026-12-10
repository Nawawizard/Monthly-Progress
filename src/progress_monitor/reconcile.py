"""Rekonsiliasi hasil engine terhadap nilai cache workbook referensi."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .engine import s_curve
from .importer import CURVE_SHEET, PM_SHEET, _num, _text, load_workbooks, month_sheets
from .repository import Repository

TOLERANCE = 1e-4  # toleransi spesifikasi (desimal)


@dataclass
class Diff:
    where: str
    app: float
    excel: float

    @property
    def delta(self) -> float:
        return self.app - self.excel


@dataclass
class ReconcileReport:
    checked: int = 0
    max_abs_diff: float = 0.0
    diffs: list[Diff] = field(default_factory=list)  # selisih > tolerance
    notes: list[str] = field(default_factory=list)

    def add(self, where: str, app: float, excel: float, tol: float = TOLERANCE) -> None:
        self.checked += 1
        d = abs(app - excel)
        self.max_abs_diff = max(self.max_abs_diff, d)
        if d > tol:
            self.diffs.append(Diff(where, app, excel))

    @property
    def ok(self) -> bool:
        return not self.diffs

    def summary(self) -> str:
        s = (f"{self.checked} nilai dibandingkan, selisih maksimum {self.max_abs_diff:.3e}, "
             f"{len(self.diffs)} melebihi toleransi {TOLERANCE}.")
        return s


def reconcile(repo: Repository, project_id: int, path: str | Path) -> ReconcileReport:
    wf, wv = load_workbooks(path)
    rep = ReconcileReport()
    calc = repo.calculator(project_id)
    items = {r["source_row"]: r["id"] for r in repo.work_items(project_id, ("item",))}
    groups = {r["source_row"]: r["id"] for r in repo.work_items(project_id, ("group",))}
    group_of = {r["id"]: r["group_id"] for r in repo.work_items(project_id, ("item",))}
    pkeys = {}
    for period, sn in month_sheets(wv):
        key = period.year * 100 + period.month
        if key not in calc.period_status:
            rep.notes.append(f"Sheet {sn} tidak memiliki periode di database.")
            continue
        pkeys[key] = sn
        ws = wv[sn]
        cum = calc.cumulative(key)
        for row, iid in items.items():
            p = cum[iid]
            rep.add(f"{sn}!AI{row}", p.material, _num(ws[f"AI{row}"].value))
            rep.add(f"{sn}!AO{row}", p.service, _num(ws[f"AO{row}"].value))
            rep.add(f"{sn}!AP{row}", p.total, _num(ws[f"AP{row}"].value))
            for col, code in (("N", "material_status"), ("O", "service_status")):
                ex = _text(ws[f"{col}{row}"].value)
                if ex is not None and ex != getattr(p, code):
                    rep.notes.append(f"{sn}!{col}{row}: status Excel '{ex}' vs aplikasi '{getattr(p, code)}'.")
        for grow, gid in groups.items():
            tot = sum(cum[i].total for i, g in group_of.items() if g == gid)
            rep.add(f"{sn}!AP{grow}", tot, _num(ws[f"AP{grow}"].value))
        # baris total
        for r in range(12, ws.max_row + 1):
            if _text(ws.cell(r, 4).value) == "Total":
                rep.add(f"{sn}!AP{r} (Total)", calc.total_cumulative(key), _num(ws[f"AP{r}"].value))
                break

    # Progress Monitoring: blok per periode (kolom judul baris 9 'Realisasi <Bulan> <Tahun>')
    if PM_SHEET in wv.sheetnames:
        pm = wv[PM_SHEET]
        for c in range(1, pm.max_column + 1):
            t = _text(pm.cell(9, c).value)
            if not t or not t.startswith("Realisasi "):
                continue
            from .periods import Period
            per = Period.parse_label(t.replace("Realisasi ", ""))
            key = per.year * 100 + per.month
            if key not in calc.period_status:
                continue
            rows = calc.monitoring_rows(key)
            # kolom: c=Kum lalu %, c+1 Kum lalu kontrak, c+2 bulan ini %, c+3 bulan ini, c+4 kum %, c+5 kum
            for srow, iid in items.items():
                r = srow + 1
                m = rows[iid]
                rep.add(f"{PM_SHEET}!{pm.cell(r, c + 1).coordinate}", m.cum_prev, _num(pm.cell(r, c + 1).value))
                rep.add(f"{PM_SHEET}!{pm.cell(r, c + 3).coordinate}", m.this_period, _num(pm.cell(r, c + 3).value))
                rep.add(f"{PM_SHEET}!{pm.cell(r, c + 5).coordinate}", m.cum, _num(pm.cell(r, c + 5).value))
                pct = m.pct(m.cum)
                if pct is not None:
                    rep.add(f"{PM_SHEET}!{pm.cell(r, c + 4).coordinate}", pct, _num(pm.cell(r, c + 4).value))

    # Kurva S (Bulanan): rencana kumulatif & aktual kumulatif
    if CURVE_SHEET in wv.sheetnames:
        ws = wv[CURVE_SHEET]
        hdr = plan_cum_row = act_cum_row = None
        for r in range(1, ws.max_row + 1):
            t = (_text(ws.cell(r, 4).value) or "").lower()
            if t == "uraian pekerjaan" and hdr is None:
                hdr = r
            if t.startswith("kumulatif progess rencana") or t.startswith("kumulatif progress rencana"):
                plan_cum_row = r
            if t.startswith("kumulatif pelaksanaan"):
                act_cum_row = r
        pts = {p.period_key: p for p in s_curve(calc, repo.plans(project_id))}
        from datetime import datetime
        for c in range(1, ws.max_column + 1):
            d = ws.cell(hdr, c).value if hdr else None
            if not isinstance(d, datetime):
                continue
            key = d.year * 100 + d.month
            p = pts.get(key)
            if p is None:
                continue
            if plan_cum_row and p.plan_cum is not None:
                rep.add(f"{CURVE_SHEET}!{ws.cell(plan_cum_row, c).coordinate}", p.plan_cum,
                        _num(ws.cell(plan_cum_row, c).value))
            if act_cum_row and ws.cell(act_cum_row, c).value is not None and key in calc.period_status:
                app = p.actual_cum if p.actual_cum is not None else p.forecast_cum
                rep.add(f"{CURVE_SHEET}!{ws.cell(act_cum_row, c).coordinate}", app,
                        _num(ws.cell(act_cum_row, c).value))
    return rep
