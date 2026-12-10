import pytest

from progress_monitor.engine import (
    ACTUAL, FORECAST, Calculator, Item, ProrateEntry, StageEntry, ValidationError,
    item_progress, s_curve, validate_item_state,
)

OCT, NOV, DEC, JAN = 202610, 202611, 202612, 202701


def test_material_stages_additive():
    it = Item(1, material_weight=0.01, service_weight=0)
    p = item_progress(it, {"PO", "FAT", "RFS"})
    assert p.material == pytest.approx(0.01 * 0.4)
    assert p.material_status == "RFS"
    assert p.service_status == "N/A"


def test_all_material_stages_equal_weight():
    it = Item(1, 0.02, 0)
    p = item_progress(it, {"PO", "FAT", "RFS", "ONSITE", "MAT_INSTALLED", "COMM"})
    assert p.total == pytest.approx(0.02)


def test_service_stages_additive_not_highest():
    it = Item(1, 0, 0.0821896498155986)  # baris 40 workbook
    p = item_progress(it, {"PREP", "FAB", "SVC_INSTALLED"})
    # 10% + 30% + 55% = 95% (cache Excel AP40 Desember = 0.0780801673248187)
    assert p.total == pytest.approx(0.0780801673248187, abs=1e-15)
    assert p.service_status == "Installed (2)"


def test_prorate_contribution():
    it = Item(1, 0, 0.003436353893169)  # baris 13
    p = item_progress(it, set(), 14 / 95)
    assert p.total == pytest.approx(0.000506410047414379, abs=1e-15)
    assert p.service_status == "Prorate"


def test_status_priority_finishing_over_prorate():
    p = item_progress(Item(1, 0, 1), {"FINISH"}, 0.1)
    assert p.service_status == "Finishing"


def test_mixed_item_both_parts():
    it = Item(1, 0.004, 0.006)
    p = item_progress(it, {"PO", "PREP"})
    assert p.material == pytest.approx(0.0004)
    assert p.service == pytest.approx(0.0006)
    assert p.total == pytest.approx(0.001)


def test_validation_blocks_overflow():
    it = Item(1, 0, 0.01)
    with pytest.raises(ValidationError):
        validate_item_state(it, {"PREP", "FAB", "SVC_INSTALLED"}, 0.2)
    with pytest.raises(ValidationError):
        validate_item_state(it, set(), -0.1)
    with pytest.raises(ValidationError):
        validate_item_state(it, set(), 1.2)
    validate_item_state(it, set(), 1.0)
    validate_item_state(it, {"PREP", "FAB", "SVC_INSTALLED", "FINISH"}, 0)


def _calc(stages=(), prorates=(), status=None):
    status = status or {OCT: ACTUAL, NOV: ACTUAL, DEC: ACTUAL, JAN: FORECAST}
    return Calculator([Item(1, 0.0, 0.01), Item(2, 0.02, 0.0)], stages, prorates, status)


def test_stage_counts_from_report_period_onward():
    c = _calc([StageEntry(1, "PREP", NOV)])
    assert c.cumulative(OCT)[1].total == 0
    assert c.cumulative(NOV)[1].total == pytest.approx(0.001)
    assert c.cumulative(DEC)[1].total == pytest.approx(0.001)


def test_prorate_carry_forward_and_override():
    c = _calc(prorates=[ProrateEntry(1, OCT, 5 / 95), ProrateEntry(1, DEC, 14 / 95)])
    assert c.cumulative(NOV)[1].total == pytest.approx(0.01 * 5 / 95)
    assert c.cumulative(DEC)[1].total == pytest.approx(0.01 * 14 / 95)
    assert c.cumulative(JAN)[1].total == pytest.approx(0.01 * 14 / 95)


def test_forecast_isolated_from_actual():
    c = _calc(
        [StageEntry(2, "PO", OCT), StageEntry(2, "FAT", JAN, FORECAST)],
        [ProrateEntry(1, NOV, 0.6), ProrateEntry(1, JAN, 0.0, FORECAST)],
    )
    # actual series Januari tidak terpengaruh forecast
    assert c.cumulative(JAN, ACTUAL)[2].total == pytest.approx(0.002)
    assert c.cumulative(JAN, ACTUAL)[1].total == pytest.approx(0.006)
    # seri forecast (status Januari = forecast)
    assert c.cumulative(JAN)[2].total == pytest.approx(0.004)
    assert c.cumulative(JAN)[1].total == 0


def test_forecast_entry_ignored_once_period_is_actual():
    c = _calc([StageEntry(2, "FAT", JAN, FORECAST)],
              status={OCT: ACTUAL, NOV: ACTUAL, DEC: ACTUAL, JAN: ACTUAL})
    assert c.cumulative(JAN)[2].total == 0


def test_monitoring_rows():
    c = _calc([StageEntry(2, "PO", OCT), StageEntry(2, "FAT", NOV)])
    rows = c.monitoring_rows(NOV)
    r = rows[2]
    assert (r.cum_prev, r.this_period, r.cum) == pytest.approx((0.002, 0.002, 0.004))
    assert r.pct(r.cum) == pytest.approx(0.2)
    assert c.monitoring_rows(OCT)[2].cum_prev == 0


def test_s_curve_no_zero_for_missing_actual_and_forecast_separate():
    c = _calc([StageEntry(2, "PO", OCT), StageEntry(2, "FAT", JAN, FORECAST)])
    plan = {OCT: 0.1, NOV: 0.2, DEC: 0.3, JAN: 0.2, 202702: 0.2}
    pts = {p.period_key: p for p in s_curve(c, plan)}
    assert pts[OCT].actual_cum == pytest.approx(0.002)
    assert pts[OCT].plan_cum == pytest.approx(0.1)
    assert pts[DEC].plan_cum == pytest.approx(0.6)
    assert pts[DEC].forecast_cum == pytest.approx(0.002)  # titik sambung
    assert pts[JAN].actual_cum is None
    assert pts[JAN].forecast_cum == pytest.approx(0.004)
    assert pts[202702].actual_cum is None and pts[202702].forecast_cum is None
    assert pts[OCT].deviation == pytest.approx(0.002 - 0.1)
    assert pts[OCT].status == "Lagging"


def test_leading_when_deviation_zero():
    c = Calculator([Item(1, 0.1, 0)], [StageEntry(1, "PO", OCT)], [], {OCT: ACTUAL})
    pts = s_curve(c, {OCT: 0.01})
    assert pts[0].deviation == pytest.approx(0)
    assert pts[0].status == "Leading"
