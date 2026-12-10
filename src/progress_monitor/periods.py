"""Periode monitoring: tanggal 26 bulan sebelumnya s/d tanggal 25 bulan berjalan.

Periode diberi label menurut bulan tanggal akhirnya, mis. periode "Desember 2026"
= 26 November 2026 s/d 25 Desember 2026.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

CUTOFF_DAY = 25

BULAN_ID = (
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)


@dataclass(frozen=True, order=True)
class Period:
    year: int
    month: int

    def __post_init__(self) -> None:
        if not 1 <= self.month <= 12:
            raise ValueError(f"Bulan tidak valid: {self.month}")

    @property
    def start_date(self) -> date:
        y, m = (self.year - 1, 12) if self.month == 1 else (self.year, self.month - 1)
        return date(y, m, CUTOFF_DAY + 1)

    @property
    def end_date(self) -> date:
        return date(self.year, self.month, CUTOFF_DAY)

    @property
    def label(self) -> str:
        return f"{BULAN_ID[self.month - 1]} {self.year}"

    def contains(self, d: date) -> bool:
        return self.start_date <= d <= self.end_date

    def next(self) -> "Period":
        return Period(self.year + 1, 1) if self.month == 12 else Period(self.year, self.month + 1)

    def previous(self) -> "Period":
        return Period(self.year - 1, 12) if self.month == 1 else Period(self.year, self.month - 1)

    @classmethod
    def for_date(cls, d: date) -> "Period":
        """Periode yang memuat tanggal kejadian `d`."""
        p = cls(d.year, d.month)
        return p.next() if d.day > CUTOFF_DAY else p

    @classmethod
    def parse_label(cls, label: str) -> "Period":
        """Parse label seperti 'Desember 2026' atau 'Prog Desember 2026'."""
        parts = label.replace("Prog", "").split()
        if len(parts) != 2:
            raise ValueError(f"Label periode tidak dikenali: {label!r}")
        name, year = parts
        try:
            month = [b.lower() for b in BULAN_ID].index(name.lower()) + 1
        except ValueError:
            raise ValueError(f"Nama bulan tidak dikenali: {name!r}") from None
        return cls(int(year), month)


def check_date_in_period(d: date, period: Period) -> str | None:
    """Kembalikan pesan peringatan bila `d` di luar `period`, None bila sesuai.

    Sesuai spesifikasi: hanya peringatan, input tidak ditolak.
    """
    if period.contains(d):
        return None
    proper = Period.for_date(d)
    return (
        f"Tanggal {d:%d-%m-%Y} berada di luar periode {period.label} "
        f"({period.start_date:%d-%m-%Y} s/d {period.end_date:%d-%m-%Y}); "
        f"tanggal ini termasuk periode {proper.label}."
    )
