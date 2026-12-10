"""Smoke test UI (offscreen). Dilewati bila PySide6/Qt tidak tersedia."""
import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

DEC, JAN = 202612, 202701


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture()
def window(app, imported, tmp_path, monkeypatch):
    monkeypatch.setenv("PPM_DATA_DIR", str(tmp_path))
    from progress_monitor.ui.main_window import MainWindow
    repo, res = imported
    path = repo.conn.execute("PRAGMA database_list").fetchone()[2]
    repo.conn.close()
    w = MainWindow(path)
    w.show()
    yield w, res
    w.close()


def test_pages_load(window, app):
    w, _ = window
    for i in range(len(w.NAV)):
        w.nav.setCurrentRow(i)
        app.processEvents()
    assert w.dashboard.c_dev.sub.text() == "Leading"
    assert w.dashboard.status_bar.value.text() == "Leading"
    assert w.monitoring.table.rowCount() > 300


def test_input_edit_updates_everything(window, app):
    w, _ = window
    w.nav.setCurrentRow(1)
    page = w.input
    keys = [p.key for p in page.periods]
    page.period_cb.setCurrentIndex(keys.index(DEC))
    model = page.model
    row = next(i for i, r in enumerate(model.rows) if r.row.kind == "item" and r.row.material_weight > 0.004
               and "PO" not in r.dates)
    iid = model.rows[row].row.id
    before = model.monitor[iid].cum
    from progress_monitor.ui.input_page import CODE_AT
    col = next(c for c, code in CODE_AT.items() if code == "PO")
    assert model.setData(model.index(row, col), date(2026, 12, 1))
    assert model.monitor[iid].cum > before
    assert model.data(model.index(row, col)) == "01-12-2026"
    assert model.cells[(iid, "PO")].kind == "this"
    # halaman lain diperbarui saat dibuka
    w.nav.setCurrentRow(0)
    app.processEvents()
    assert w.dashboard.c_actual.value.text() != "15,04%"
    # prorate pada item tanpa bobot jasa ditolak
    pcol = next(c for c, code in CODE_AT.items() if code == "PRORATE")
    mrow = next(i for i, r in enumerate(model.rows) if r.row.kind == "item" and r.row.service_weight == 0)
    assert not model.setData(model.index(mrow, pcol), "10%")


def test_forecast_period_input(window, app):
    w, _ = window
    w.nav.setCurrentRow(1)
    page = w.input
    keys = [p.key for p in page.periods]
    page.period_cb.setCurrentIndex(keys.index(JAN))
    model = page.model
    assert model.period.status == "forecast"
    row = next(i for i, r in enumerate(model.rows) if r.row.kind == "item" and r.row.material_weight > 0.004)
    from progress_monitor.ui.input_page import CODE_AT
    col = next(c for c, code in CODE_AT.items() if code == "FAT")
    assert model.setData(model.index(row, col), date(2027, 1, 10))
    assert model.cells[(model.rows[row].row.id, "FAT")].kind == "forecast"
    calc = w.repo.calculator(w.pid)
    assert calc.total_cumulative(DEC) == pytest.approx(0.150441084827137, abs=1e-12)  # aktual tidak berubah


def test_add_period_via_repo_refreshes(window, app):
    w, _ = window
    w.repo.add_next_period(w.pid)
    w._project_data_changed()
    w.nav.setCurrentRow(3)
    app.processEvents()
    assert w.curve.table.columnCount() >= 12
