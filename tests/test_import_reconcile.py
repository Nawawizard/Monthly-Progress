from datetime import date

import pytest

from progress_monitor.db import connect
from progress_monitor.engine import ACTUAL, FORECAST, ValidationError, s_curve
from progress_monitor.periods import Period
from progress_monitor.reconcile import reconcile
from progress_monitor.repository import Repository

OCT, NOV, DEC, JAN, FEB = 202610, 202611, 202612, 202701, 202702


def _item(repo, pid, row):
    return next(r for r in repo.work_items(pid, ("item",)) if r["source_row"] == row)


def test_1_import_structure(imported):
    repo, res = imported
    pid = res.project_id
    p = repo.project(pid)
    assert p["project_name"].startswith("Perbaikan Tangki Timbun No. 215")
    assert p["contract_number"] == "3950527210"
    assert len(repo.work_items(pid, ("item",))) == 384
    assert len(repo.work_items(pid, ("group",))) == 9
    mw, sw = repo.weight_totals(pid)
    assert mw == pytest.approx(0.266716647693927, abs=1e-12)
    assert sw == pytest.approx(0.733283352306073, abs=1e-12)
    assert mw + sw == pytest.approx(1.0, abs=1e-12)
    assert res.count("ERROR") == 0


def test_1b_hierarchy(imported):
    repo, res = imported
    pid = res.project_id
    it = _item(repo, pid, 74)  # di bawah A.1 -> A -> grup III
    parent = repo.work_item(it["parent_id"])
    assert parent["item_number"] == "A.1"
    assert repo.work_item(parent["parent_id"])["item_number"] == "A"
    assert repo.work_item(it["group_id"])["item_number"] == "III"


def test_2_reconciliation(imported, workbook_path):
    repo, res = imported
    rep = reconcile(repo, res.project_id, workbook_path)
    assert rep.checked > 10000
    assert rep.ok, rep.diffs[:5]
    assert rep.max_abs_diff < 1e-12
    assert not rep.notes


def test_3_forecast_status(imported):
    repo, res = imported
    st = {p["period_key"]: p["status"] for p in repo.periods(res.project_id)}
    assert st == {OCT: ACTUAL, NOV: ACTUAL, DEC: ACTUAL, JAN: FORECAST}
    calc = repo.calculator(res.project_id)
    pts = {p.period_key: p for p in s_curve(calc, repo.plans(res.project_id))}
    assert pts[JAN].actual_cum is None
    assert pts[JAN].forecast_cum == pytest.approx(0.214436693114896, abs=1e-12)
    assert pts[DEC].actual_cum == pytest.approx(0.150441084827137, abs=1e-12)
    # garis aktual Januari tidak terpengaruh forecast
    assert calc.total_cumulative(JAN, ACTUAL) == pytest.approx(calc.total_cumulative(DEC, ACTUAL))


def test_out_of_period_entry_kept_in_reported_period(imported):
    repo, res = imported
    it = _item(repo, res.project_id, 40)
    e = next(e for e in repo.stage_entries(it["id"]) if e["stage_code"] == "SVC_INSTALLED")
    assert e["stage_date"] == "2026-11-26" and e["period_key"] == NOV


def test_4_input_propagates(imported):
    repo, res = imported
    pid = res.project_id
    it = _item(repo, pid, 74)  # material + jasa
    dec = repo.period_by_key(pid, DEC)["id"]
    before = repo.calculator(pid)
    r = repo.set_stage_date(it["id"], "PO", date(2026, 12, 1), dec)
    assert r.warnings == []
    after = repo.calculator(pid)
    inc = it["material_weight"] * 0.10
    assert after.cumulative(DEC)[it["id"]].total - before.cumulative(DEC)[it["id"]].total == pytest.approx(inc)
    assert after.cumulative(NOV)[it["id"]].total == before.cumulative(NOV)[it["id"]].total
    m = after.monitoring_rows(DEC)[it["id"]]
    assert m.this_period == pytest.approx(inc)
    pts = {p.period_key: p for p in s_curve(after, repo.plans(pid))}
    assert pts[DEC].actual_cum - before.total_cumulative(DEC) == pytest.approx(inc)
    # audit log
    assert repo.history(it["id"])[0]["action"] == "stage:PO:actual"


def test_out_of_period_warning(imported):
    repo, res = imported
    pid = res.project_id
    it = _item(repo, pid, 74)
    dec = repo.period_by_key(pid, DEC)["id"]
    r = repo.set_stage_date(it["id"], "PO", date(2026, 12, 27), dec)
    assert "Januari 2027" in r.warnings[0]


def test_stage_order_warning(imported):
    repo, res = imported
    pid = res.project_id
    it = _item(repo, pid, 74)
    dec = repo.period_by_key(pid, DEC)["id"]
    repo.set_stage_date(it["id"], "FAT", date(2026, 12, 1), dec)
    r = repo.set_stage_date(it["id"], "PO", date(2026, 12, 5), dec)
    assert any("lebih awal" in w for w in r.warnings)


def test_5_prorate(imported):
    repo, res = imported
    pid = res.project_id
    it = _item(repo, pid, 13)
    dec = repo.period_by_key(pid, DEC)["id"]
    repo.set_prorate(it["id"], dec, 20 / 95, "20/95")
    calc = repo.calculator(pid)
    assert calc.cumulative(DEC)[it["id"]].total == pytest.approx(it["service_weight"] * 20 / 95)
    assert calc.cumulative(NOV)[it["id"]].total == pytest.approx(it["service_weight"] * 10 / 95)
    with pytest.raises(ValidationError):
        repo.set_prorate(it["id"], dec, 1.5)
    # prorate + tahap jasa > 100% diblokir dan tidak tersimpan
    repo.set_stage_date(it["id"], "SVC_INSTALLED", date(2026, 12, 1), dec)  # 21% + 55%
    with pytest.raises(ValidationError):
        repo.set_stage_date(it["id"], "FAB", date(2026, 12, 1), dec)        # +30% > 100%
    assert "FAB" not in repo.stage_dates(it["id"])


def test_cumulative_drop_warning(imported):
    repo, res = imported
    pid = res.project_id
    it = _item(repo, pid, 13)
    dec = repo.period_by_key(pid, DEC)["id"]
    r = repo.set_prorate(it["id"], dec, 1 / 95)
    assert any("turun" in w for w in r.warnings)


def test_6_add_period(imported):
    repo, res = imported
    pid = res.project_id
    n_items = len(repo.work_items(pid))
    feb_id = repo.add_next_period(pid)
    feb = repo.period(feb_id)
    assert feb["period_key"] == FEB and feb["status"] == FORECAST
    assert feb["start_date"] == "2027-01-26" and feb["end_date"] == "2027-02-25"
    assert len(repo.work_items(pid)) == n_items
    calc = repo.calculator(pid)
    assert calc.total_cumulative(FEB) == pytest.approx(calc.total_cumulative(JAN))
    rows = calc.monitoring_rows(FEB)
    assert sum(r.this_period for r in rows.values()) == pytest.approx(0)
    pts = {p.period_key: p for p in s_curve(calc, repo.plans(pid))}
    assert pts[FEB].forecast_cum is not None
    with pytest.raises(ValidationError):
        repo.add_period(pid, Period(2027, 2))


def test_promote_forecast_to_actual(imported):
    repo, res = imported
    pid = res.project_id
    jan = repo.period_by_key(pid, JAN)
    before = repo.calculator(pid).total_cumulative(JAN, FORECAST)
    repo.set_period_status(jan["id"], ACTUAL)
    calc = repo.calculator(pid)
    assert calc.series_for(JAN) == ACTUAL
    assert calc.total_cumulative(JAN) == pytest.approx(before)


def test_locked_period(imported):
    repo, res = imported
    pid = res.project_id
    it = _item(repo, pid, 74)
    oct_ = repo.period_by_key(pid, OCT)["id"]
    repo.set_period_locked(oct_, True)
    with pytest.raises(PermissionError):
        repo.set_stage_date(it["id"], "PO", date(2026, 10, 1), oct_)
    repo.set_stage_date(it["id"], "PO", date(2026, 10, 1), oct_, allow_locked=True)


def test_8_persistence(imported, tmp_path):
    repo, res = imported
    path = tmp_path / "monitoring.db"
    total = repo.calculator(res.project_id).total_cumulative(DEC)
    repo.conn.close()
    repo2 = Repository(connect(path))
    assert repo2.calculator(res.project_id).total_cumulative(DEC) == pytest.approx(total)


def test_backup_restore(imported, tmp_path):
    from progress_monitor import db
    repo, res = imported
    bpath = db.backup(repo.conn, tmp_path / "b.db")
    target = tmp_path / "restored.db"
    db.restore(target, bpath)
    r2 = Repository(connect(target))
    assert len(r2.work_items(res.project_id, ("item",))) == 384
