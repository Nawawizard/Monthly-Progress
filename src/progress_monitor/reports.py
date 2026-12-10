"""Penyusun tabel laporan (dipakai UI dan ekspor Excel)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .engine import ACTUAL, FORECAST, Calculator, CurvePoint, MonitoringRow, s_curve
from .periods import Period
from .repository import Repository
from .stages import DATE_STAGES


@dataclass
class PeriodInfo:
    id: int
    key: int
    label: str
    status: str
    is_locked: bool
    start: date
    end: date

    @property
    def period(self) -> Period:
        return Period(self.key // 100, self.key % 100)


def period_infos(repo: Repository, pid: int) -> list[PeriodInfo]:
    return [PeriodInfo(r["id"], r["period_key"], r["period_label"], r["status"], bool(r["is_locked"]),
                       date.fromisoformat(r["start_date"]), date.fromisoformat(r["end_date"]))
            for r in repo.periods(pid)]


@dataclass
class TableRow:
    id: int
    kind: str
    number: str | None
    description: str | None
    unit: str | None
    material_weight: float
    service_weight: float
    depth: int
    group_id: int | None
    parent_id: int | None

    @property
    def weight(self) -> float:
        return self.material_weight + self.service_weight


def structure(repo: Repository, pid: int) -> list[TableRow]:
    rows = repo.work_items(pid)
    by_id = {r["id"]: r for r in rows}
    out = []
    depth_cache: dict[int, int] = {}

    def depth(r) -> int:
        if r["id"] in depth_cache:
            return depth_cache[r["id"]]
        d = 0 if r["parent_id"] is None else depth(by_id[r["parent_id"]]) + 1
        depth_cache[r["id"]] = d
        return d

    # bobot grup/header = jumlah item turunan
    sums: dict[int, list[float]] = {}
    for r in rows:
        if r["kind"] == "item":
            p = r["parent_id"]
            while p is not None:
                s = sums.setdefault(p, [0.0, 0.0])
                s[0] += r["material_weight"]
                s[1] += r["service_weight"]
                p = by_id[p]["parent_id"]
    for r in rows:
        mw, sw = (r["material_weight"], r["service_weight"]) if r["kind"] == "item" else tuple(sums.get(r["id"], (0.0, 0.0)))
        out.append(TableRow(r["id"], r["kind"], r["item_number"], r["description"], r["unit"],
                            mw, sw, depth(r), r["group_id"], r["parent_id"]))
    return out


def descendants_items(rows: list[TableRow]) -> dict[int, list[int]]:
    """Untuk tiap grup/header: daftar id item turunannya."""
    by_id = {r.id: r for r in rows}
    out: dict[int, list[int]] = {}
    for r in rows:
        if r.kind != "item":
            continue
        p = r.parent_id
        while p is not None:
            out.setdefault(p, []).append(r.id)
            p = by_id[p].parent_id
    return out


@dataclass
class MonitoringCell:
    cum_prev: float
    this_period: float
    cum: float
    weight: float

    def pct(self, v: float) -> float | None:
        return v / self.weight if self.weight else None


@dataclass
class MonitoringTable:
    periods: list[PeriodInfo]
    rows: list[TableRow]
    cells: dict[tuple[int, int], MonitoringCell]  # (row_id, period_key)
    totals: dict[int, MonitoringCell]


def monitoring_table(repo: Repository, pid: int, calc: Calculator | None = None) -> MonitoringTable:
    calc = calc or repo.calculator(pid)
    periods = period_infos(repo, pid)
    rows = structure(repo, pid)
    desc = descendants_items(rows)
    cells: dict[tuple[int, int], MonitoringCell] = {}
    totals: dict[int, MonitoringCell] = {}
    for p in periods:
        mr: dict[int, MonitoringRow] = calc.monitoring_rows(p.key)
        for r in rows:
            if r.kind == "item":
                m = mr[r.id]
                cells[(r.id, p.key)] = MonitoringCell(m.cum_prev, m.this_period, m.cum, m.weight)
            elif r.id in desc:
                ids = desc[r.id]
                cells[(r.id, p.key)] = MonitoringCell(
                    sum(mr[i].cum_prev for i in ids), sum(mr[i].this_period for i in ids),
                    sum(mr[i].cum for i in ids), r.weight)
        totals[p.key] = MonitoringCell(sum(m.cum_prev for m in mr.values()),
                                       sum(m.this_period for m in mr.values()),
                                       sum(m.cum for m in mr.values()),
                                       sum(m.weight for m in mr.values()))
    return MonitoringTable(periods, rows, cells, totals)


@dataclass
class SheetRow:
    """Satu baris sheet 'Prog <bulan>' sesuai kondisi s/d periode."""
    row: TableRow
    dates: dict[str, date] = field(default_factory=dict)
    prorate: float = 0.0
    prorate_expr: str | None = None
    by_stage: dict[str, float] = field(default_factory=dict)
    material: float = 0.0
    service: float = 0.0
    material_status: str = ""
    service_status: str = ""

    @property
    def total(self) -> float:
        return self.material + self.service


def progress_sheet(repo: Repository, pid: int, period_key: int, calc: Calculator | None = None) -> list[SheetRow]:
    calc = calc or repo.calculator(pid)
    series = calc.series_for(period_key)
    statuses = calc.period_status
    stage_rows = repo.conn.execute(
        "SELECT s.work_item_id, s.stage_code, s.stage_date, s.data_type, p.period_key FROM stage_entries s "
        "JOIN periods p ON p.id=s.report_period_id WHERE s.project_id=?", (pid,)).fetchall()
    dates: dict[int, dict[str, date]] = {}
    for r in sorted(stage_rows, key=lambda r: r["data_type"] == ACTUAL):  # actual menimpa forecast
        usable = r["data_type"] == ACTUAL or (series == FORECAST and statuses.get(r["period_key"]) == FORECAST)
        if usable and r["period_key"] <= period_key:
            dates.setdefault(r["work_item_id"], {})[r["stage_code"]] = date.fromisoformat(r["stage_date"])
    pr_rows = repo.conn.execute(
        "SELECT r.work_item_id, r.fraction, r.expression, r.data_type, p.period_key FROM prorate_entries r "
        "JOIN periods p ON p.id=r.period_id WHERE r.project_id=? ORDER BY p.period_key, r.data_type='forecast'",
        (pid,)).fetchall()
    expr: dict[int, str | None] = {}
    for r in pr_rows:
        usable = r["data_type"] == ACTUAL or (series == FORECAST and statuses.get(r["period_key"]) == FORECAST)
        if usable and r["period_key"] <= period_key:
            expr[r["work_item_id"]] = r["expression"] if r["fraction"] > 0 else None
    cum = calc.cumulative(period_key)
    out = []
    for tr in structure(repo, pid):
        sr = SheetRow(tr)
        if tr.kind == "item":
            p = cum[tr.id]
            sr.dates = dates.get(tr.id, {})
            sr.prorate = calc.prorate_at(tr.id, period_key, series)
            sr.prorate_expr = expr.get(tr.id)
            sr.by_stage = p.by_stage
            sr.material, sr.service = p.material, p.service
            sr.material_status, sr.service_status = p.material_status, p.service_status
        out.append(sr)
    return out


def curve(repo: Repository, pid: int, calc: Calculator | None = None) -> list[CurvePoint]:
    return s_curve(calc or repo.calculator(pid), repo.plans(pid))


@dataclass
class DashboardData:
    project: dict
    total_weight: float
    last_period: PeriodInfo | None
    last_actual: PeriodInfo | None
    actual_cum: float | None
    actual_this: float | None
    plan_cum: float | None
    deviation: float | None
    status: str | None
    forecast_cum: float | None
    unfinished: list[tuple[TableRow, float]]
    points: list[CurvePoint]
    groups: list[tuple[TableRow, float, float | None]] = field(default_factory=list)  # (grup, %aktual, %proyeksi)
    material_done: float = 0.0
    service_done: float = 0.0
    material_weight: float = 0.0
    service_weight: float = 0.0
    items_done: int = 0
    items_progress: int = 0
    items_not_started: int = 0


def dashboard(repo: Repository, pid: int) -> DashboardData:
    calc = repo.calculator(pid)
    periods = period_infos(repo, pid)
    pts = s_curve(calc, repo.plans(pid))
    by_key = {p.period_key: p for p in pts}
    actual = [p for p in periods if p.status == ACTUAL]
    la = actual[-1] if actual else None
    pt = by_key.get(la.key) if la else None
    fc = [p for p in periods if p.status == FORECAST]
    mw, sw = repo.weight_totals(pid)
    unfinished = []
    rows = structure(repo, pid)
    groups: list[tuple[TableRow, float, float | None]] = []
    mat_done = svc_done = 0.0
    done = prog = none = 0
    if la:
        cum = calc.cumulative(la.key)
        for r in rows:
            if r.kind != "item" or r.weight <= 0:
                continue
            t = cum[r.id].total
            mat_done += cum[r.id].material
            svc_done += cum[r.id].service
            if t >= r.weight - 1e-12:
                done += 1
            else:
                unfinished.append((r, t / r.weight))
                if t > 0:
                    prog += 1
                else:
                    none += 1
        fcum = calc.cumulative(fc[-1].key) if fc else None
        desc = descendants_items(rows)
        for g in (r for r in rows if r.kind == "group"):
            ids = desc.get(g.id, [])
            if not g.weight:
                continue
            a = sum(cum[i].total for i in ids) / g.weight
            f = sum(fcum[i].total for i in ids) / g.weight if fcum else None
            groups.append((g, a, f))
    return DashboardData(
        project=dict(repo.project(pid)), total_weight=mw + sw,
        last_period=periods[-1] if periods else None, last_actual=la,
        actual_cum=pt.actual_cum if pt else None, actual_this=pt.actual if pt else None,
        plan_cum=pt.plan_cum if pt else None, deviation=pt.deviation if pt else None,
        status=pt.status if pt else None,
        forecast_cum=by_key[fc[-1].key].forecast_cum if fc else None,
        unfinished=unfinished, points=pts, groups=groups,
        material_done=mat_done, service_done=svc_done, material_weight=mw, service_weight=sw,
        items_done=done, items_progress=prog, items_not_started=none,
    )


def fmt_pct(v: float | None, digits: int = 4) -> str:
    if v is None:
        return "-"
    return f"{v * 100:,.{digits}f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def period_label(key: int) -> str:
    return Period(key // 100, key % 100).label


def stage_columns() -> list[str]:
    return [s.code for s in DATE_STAGES]
