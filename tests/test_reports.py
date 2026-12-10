import pytest

from progress_monitor import reports

DEC, JAN = 202612, 202701


def test_monitoring_table_totals(imported):
    repo, res = imported
    t = reports.monitoring_table(repo, res.project_id)
    assert t.totals[DEC].cum == pytest.approx(0.150441084827137, abs=1e-12)
    assert t.totals[JAN].cum_prev == pytest.approx(0.150441084827137, abs=1e-12)
    groups = [r for r in t.rows if r.kind == "group"]
    assert sum(t.cells[(g.id, DEC)].cum for g in groups) == pytest.approx(t.totals[DEC].cum)
    g1 = groups[0]
    assert t.cells[(g1.id, DEC)].cum == pytest.approx(0.0941206251674891, abs=1e-12)
    assert g1.weight == pytest.approx(0.183620360593563, abs=1e-12)


def test_progress_sheet_matches(imported):
    repo, res = imported
    rows = reports.progress_sheet(repo, res.project_id, JAN)
    r51 = next(r for r in rows if r.row.kind == "item" and r.row.description.startswith("Pekerjaan persiapan Automatic"))
    assert "SVC_INSTALLED" in r51.dates and r51.prorate == 0
    r13 = next(r for r in rows if r.row.kind == "item" and r.row.description.startswith("Mobilisasi"))
    assert r13.prorate_expr == "14/95"
    assert sum(r.total for r in rows) == pytest.approx(0.214436693114896, abs=1e-12)


def test_dashboard(imported):
    repo, res = imported
    d = reports.dashboard(repo, res.project_id)
    assert d.last_actual.key == DEC
    assert d.actual_cum == pytest.approx(0.150441084827137, abs=1e-12)
    assert d.plan_cum == pytest.approx(0.130096330897389, abs=1e-12)
    assert d.status == "Leading"
    assert d.forecast_cum == pytest.approx(0.214436693114896, abs=1e-12)
    assert len(d.unfinished) > 300


def test_fmt_pct():
    assert reports.fmt_pct(0.150441084827137, 2) == "15,04%"
    assert reports.fmt_pct(None) == "-"
