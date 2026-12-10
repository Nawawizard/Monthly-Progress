"""Peringatan (tidak memblokir). Pemblokiran ada di engine.validate_item_state."""
from __future__ import annotations

from datetime import date

from .engine import Calculator
from .periods import Period, check_date_in_period
from .stages import MATERIAL_STAGES, SERVICE_STAGES, stage_label

__all__ = ["check_date_in_period", "stage_order_warnings", "cumulative_drop_warnings"]


def stage_order_warnings(dates: dict[str, date]) -> list[str]:
    """Tanggal tahap harus tidak mundur mengikuti urutan tahap pada kategori yang sama."""
    out = []
    for seq in (MATERIAL_STAGES, SERVICE_STAGES):
        prev_code, prev_date = None, None
        for st in seq:
            d = dates.get(st.code)
            if d is None:
                continue
            if prev_date is not None and d < prev_date:
                out.append(
                    f"Tanggal {stage_label(st.code)} ({d:%d-%m-%Y}) lebih awal dari "
                    f"{stage_label(prev_code)} ({prev_date:%d-%m-%Y})."
                )
            prev_code, prev_date = st.code, d
    return out


def cumulative_drop_warnings(calc: Calculator, item_id: int) -> list[str]:
    """Kumulatif item tidak boleh turun antar periode (hanya peringatan)."""
    out = []
    prev = None
    for k in calc.period_keys:
        v = calc.cumulative(k)[item_id].total
        if prev is not None and v < prev[1] - 1e-12:
            p, c = Period(prev[0] // 100, prev[0] % 100), Period(k // 100, k % 100)
            out.append(
                f"Kumulatif turun dari {prev[1]:.6%} ({p.label}) menjadi {v:.6%} ({c.label}). "
                "Periksa perubahan Prorate / tanggal tahap."
            )
        prev = (k, v)
    return out
