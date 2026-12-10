"""Mesin perhitungan progres. Murni (tanpa UI / database) agar mudah diuji.

Replikasi formula workbook referensi (lihat WORKBOOK_MAPPING.md):

    Material  AC..AH = IF(tahap terisi, J x bobot_tahap, 0);  AI = SUM(AC:AH)
    Jasa      AJ,AK,AL,AN = IF(tahap terisi, K x bobot_tahap, 0)
              AM = IF(Z > 0, K x Z, 0)                    (Prorate, fraksi manual)
              AO = SUM(AJ:AN)
    Total     AP = AI + AO
    Progress Monitoring: Kumulatif = AP periode tsb; Bulan ini = Kum ini - Kum lalu;
              % tiap jenis pekerjaan = Kumulatif / L (L = J + K).

Kontribusi tahap bersifat ADITIF (bukan "tahap tertinggi").

Semantik periode:
- Tanggal tahap dicatat bersama *periode laporan* (periode tempat tanggal itu diinput).
  Tahap dihitung pada periode laporan tersebut dan seluruh periode sesudahnya.
  Ini sama dengan perilaku workbook (mis. Y40 = 26-11-2026 sudah dihitung di
  November) dan memungkinkan input di luar periode yang hanya diberi peringatan.
- Prorate disimpan per periode dan berlaku "carry forward": nilai pada periode P =
  entri terakhir dengan periode <= P. Nilai 0 berarti prorate dihapus.
- Data Forecast hanya dipakai pada periode berstatus Forecast; data Actual selalu
  menjadi dasar. Pada seri forecast, entri forecast menimpa actual di periode yang sama.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping

from .stages import (
    MATERIAL_STAGES,
    MATERIAL_STATUS_ORDER,
    NO_PROGRESS,
    NOT_APPLICABLE,
    SERVICE_STAGES,
    SERVICE_STATUS_ORDER,
    stage_label,
)

ACTUAL = "actual"
FORECAST = "forecast"
EPS = 1e-12


# ---------------------------------------------------------------------------
# Data model (input engine)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Item:
    id: int
    material_weight: float
    service_weight: float
    group_id: int | None = None

    @property
    def total_weight(self) -> float:
        return self.material_weight + self.service_weight


@dataclass(frozen=True)
class StageEntry:
    item_id: int
    stage_code: str
    period_key: int  # periode laporan, yyyymm
    data_type: str = ACTUAL


@dataclass(frozen=True)
class ProrateEntry:
    item_id: int
    period_key: int
    fraction: float
    data_type: str = ACTUAL


@dataclass
class ItemProgress:
    material: float = 0.0
    service: float = 0.0
    by_stage: dict[str, float] = field(default_factory=dict)
    material_status: str = NO_PROGRESS
    service_status: str = NO_PROGRESS

    @property
    def total(self) -> float:
        return self.material + self.service


class ValidationError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Perhitungan per item
# ---------------------------------------------------------------------------
def item_progress(item: Item, stages: Iterable[str], prorate: float = 0.0) -> ItemProgress:
    """Realisasi bobot satu item (kolom AC..AP)."""
    present = set(stages)
    res = ItemProgress()
    for st in MATERIAL_STAGES:
        v = item.material_weight * st.weight if st.code in present else 0.0
        res.by_stage[st.code] = v
        res.material += v
    for st in SERVICE_STAGES:
        v = item.service_weight * st.weight if st.code in present else 0.0
        res.by_stage[st.code] = v
        res.service += v
    pr = item.service_weight * prorate if prorate > 0 else 0.0
    res.by_stage["PRORATE"] = pr
    res.service += pr

    res.material_status = _status(item.material_weight, present, MATERIAL_STATUS_ORDER)
    present_s = present | ({"PRORATE"} if prorate > 0 else set())
    res.service_status = _status(item.service_weight, present_s, SERVICE_STATUS_ORDER)
    return res


def _status(weight: float, present: set[str], order: tuple[str, ...]) -> str:
    if weight == 0:
        return NOT_APPLICABLE
    for code in order:
        if code in present:
            return stage_label(code)
    return NO_PROGRESS


def service_fraction(stages: Iterable[str], prorate: float) -> float:
    present = set(stages)
    return sum(s.weight for s in SERVICE_STAGES if s.code in present) + max(prorate, 0.0)


def validate_item_state(item: Item, stages: Iterable[str], prorate: float) -> None:
    """Blokir kondisi yang membuat realisasi melebihi bobot item."""
    if prorate < 0:
        raise ValidationError("Prorate tidak boleh negatif.")
    if prorate > 1 + EPS:
        raise ValidationError("Prorate tidak boleh melebihi 100%.")
    frac = service_fraction(stages, prorate)
    if frac > 1 + 1e-9:
        raise ValidationError(
            f"Realisasi Jasa menjadi {frac:.2%} dari bobot Jasa (maks. 100%). "
            "Kurangi Prorate atau hapus tanggal tahap Jasa."
        )
    p = item_progress(item, stages, prorate)
    if p.total > item.total_weight + 1e-12:
        raise ValidationError("Realisasi melebihi bobot kontrak item.")


# ---------------------------------------------------------------------------
# Perhitungan per periode
# ---------------------------------------------------------------------------
class Calculator:
    """Menghitung kumulatif per item untuk tiap periode.

    period_status: {period_key: ACTUAL | FORECAST}
    """

    def __init__(
        self,
        items: Iterable[Item],
        stage_entries: Iterable[StageEntry],
        prorate_entries: Iterable[ProrateEntry],
        period_status: Mapping[int, str],
    ) -> None:
        self.items = {i.id: i for i in items}
        self.period_status = dict(period_status)
        self.period_keys = sorted(self.period_status)
        self._stages: dict[int, list[StageEntry]] = {}
        for e in stage_entries:
            self._stages.setdefault(e.item_id, []).append(e)
        self._prorates: dict[int, list[ProrateEntry]] = {}
        for p in prorate_entries:
            self._prorates.setdefault(p.item_id, []).append(p)
        for lst in self._prorates.values():
            lst.sort(key=lambda p: (p.period_key, p.data_type == FORECAST))
        self._cache: dict[tuple[int, str], dict[int, ItemProgress]] = {}

    # -- helpers ----------------------------------------------------------
    def series_for(self, period_key: int) -> str:
        return self.period_status.get(period_key, ACTUAL)

    def _usable(self, data_type: str, period_key: int, series: str) -> bool:
        if data_type == ACTUAL:
            return True
        return series == FORECAST and self.period_status.get(period_key) == FORECAST

    def stages_at(self, item_id: int, period_key: int, series: str) -> set[str]:
        return {
            e.stage_code
            for e in self._stages.get(item_id, ())
            if e.period_key <= period_key and self._usable(e.data_type, e.period_key, series)
        }

    def prorate_at(self, item_id: int, period_key: int, series: str) -> float:
        val = 0.0
        for p in self._prorates.get(item_id, ()):  # terurut: periode, actual lalu forecast
            if p.period_key <= period_key and self._usable(p.data_type, p.period_key, series):
                val = p.fraction
        return val

    # -- API --------------------------------------------------------------
    def cumulative(self, period_key: int, series: str | None = None) -> dict[int, ItemProgress]:
        series = series or self.series_for(period_key)
        key = (period_key, series)
        if key not in self._cache:
            self._cache[key] = {
                iid: item_progress(it, self.stages_at(iid, period_key, series),
                                   self.prorate_at(iid, period_key, series))
                for iid, it in self.items.items()
            }
        return self._cache[key]

    def total_cumulative(self, period_key: int, series: str | None = None) -> float:
        return sum(p.total for p in self.cumulative(period_key, series).values())

    def previous_key(self, period_key: int) -> int | None:
        prev = [k for k in self.period_keys if k < period_key]
        return prev[-1] if prev else None

    def monitoring_rows(self, period_key: int) -> dict[int, "MonitoringRow"]:
        """Blok Progress Monitoring untuk satu periode (per item)."""
        series = self.series_for(period_key)
        cur = self.cumulative(period_key, series)
        prev_key = self.previous_key(period_key)
        # kumulatif bulan lalu = nilai yang dilaporkan pada periode sebelumnya
        prev = self.cumulative(prev_key) if prev_key is not None else {}
        out = {}
        for iid, it in self.items.items():
            c = cur[iid].total
            p = prev[iid].total if prev_key is not None else 0.0
            out[iid] = MonitoringRow(it.total_weight, p, c - p, c)
        return out


@dataclass(frozen=True)
class MonitoringRow:
    weight: float
    cum_prev: float
    this_period: float
    cum: float

    def pct(self, value: float) -> float | None:
        """Presentasi Total Tiap Jenis Pekerjaan = nilai / L."""
        return value / self.weight if self.weight else None


# ---------------------------------------------------------------------------
# Kurva S
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CurvePoint:
    period_key: int
    plan: float | None
    plan_cum: float | None
    actual: float | None       # progress bulan ini (hanya periode Actual)
    actual_cum: float | None
    forecast_cum: float | None  # hanya periode Forecast (+ titik sambung actual terakhir)

    @property
    def deviation(self) -> float | None:
        if self.actual_cum is None or self.plan_cum is None:
            return None
        return self.actual_cum - self.plan_cum

    @property
    def status(self) -> str | None:
        d = self.deviation
        if d is None:
            return None
        return "Leading" if d >= -1e-12 else "Lagging"


def s_curve(calc: Calculator, plan_by_period: Mapping[int, float]) -> list[CurvePoint]:
    """Gabungkan rencana (per bulan) dengan realisasi. Periode tanpa data aktual
    bernilai None (tidak digambar sebagai nol)."""
    keys = sorted(set(plan_by_period) | set(calc.period_keys))
    pts: list[CurvePoint] = []
    plan_cum = 0.0
    prev_actual = 0.0
    last_actual_key = max((k for k in calc.period_keys if calc.series_for(k) == ACTUAL), default=None)
    for k in keys:
        plan = plan_by_period.get(k)
        if plan is not None:
            plan_cum += plan
        pc = plan_cum if any(pk <= k for pk in plan_by_period) else None
        actual = actual_cum = fc = None
        if k in calc.period_status:
            if calc.series_for(k) == ACTUAL:
                actual_cum = calc.total_cumulative(k, ACTUAL)
                actual = actual_cum - prev_actual
                prev_actual = actual_cum
                if k == last_actual_key and any(
                        calc.series_for(x) == FORECAST for x in calc.period_keys if x > k):
                    fc = actual_cum  # titik sambung garis forecast
            else:
                fc = calc.total_cumulative(k, FORECAST)
        pts.append(CurvePoint(k, plan, pc, actual, actual_cum, fc))
    return pts
