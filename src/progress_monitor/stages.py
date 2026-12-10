"""Definisi tahapan (work step) dan bobotnya, sesuai baris 8 & 10 sheet bulanan.

Kolom Excel (sheet "Prog <Bulan> <Tahun>"):
    Q PO | R FAT | S RFS | T On Site | U Installed | V Comm      -> Material (bobot x kolom J)
    W Preparation | X Fabrication | Y Installed (2) | AA Finishing -> Jasa (bobot x kolom K)
    Z Prorate (fraksi manual)                                      -> Jasa: K x fraksi
"""
from __future__ import annotations

from dataclasses import dataclass

MATERIAL = "material"
SERVICE = "service"


@dataclass(frozen=True)
class Stage:
    code: str
    label: str
    category: str  # MATERIAL | SERVICE
    weight: float
    excel_col: str  # kolom input pada sheet bulanan
    calc_col: str   # kolom realisasi bobot pada sheet bulanan


MATERIAL_STAGES: tuple[Stage, ...] = (
    Stage("PO", "PO", MATERIAL, 0.10, "Q", "AC"),
    Stage("FAT", "FAT", MATERIAL, 0.10, "R", "AD"),
    Stage("RFS", "RFS", MATERIAL, 0.20, "S", "AE"),
    Stage("ONSITE", "On Site", MATERIAL, 0.35, "T", "AF"),
    Stage("MAT_INSTALLED", "Installed", MATERIAL, 0.20, "U", "AG"),
    Stage("COMM", "Comm", MATERIAL, 0.05, "V", "AH"),
)

SERVICE_STAGES: tuple[Stage, ...] = (
    Stage("PREP", "Preparation", SERVICE, 0.10, "W", "AJ"),
    Stage("FAB", "Fabrication", SERVICE, 0.30, "X", "AK"),
    Stage("SVC_INSTALLED", "Installed (2)", SERVICE, 0.55, "Y", "AL"),
    Stage("FINISH", "Finishing", SERVICE, 0.05, "AA", "AN"),
)

DATE_STAGES: tuple[Stage, ...] = MATERIAL_STAGES + SERVICE_STAGES
STAGES_BY_CODE: dict[str, Stage] = {s.code: s for s in DATE_STAGES}

PRORATE_COL = "Z"
PRORATE_CALC_COL = "AM"

# Urutan kolom input pada tabel aplikasi (Prorate di antara Installed (2) dan Finishing,
# sama dengan workbook).
INPUT_COLUMNS: tuple[str, ...] = (
    "PO", "FAT", "RFS", "ONSITE", "MAT_INSTALLED", "COMM",
    "PREP", "FAB", "SVC_INSTALLED", "PRORATE", "FINISH",
)

# Status teks (kolom N / O): tahap tertinggi yang terisi. Hanya label, bukan dasar hitung.
MATERIAL_STATUS_ORDER = ("COMM", "MAT_INSTALLED", "ONSITE", "RFS", "FAT", "PO")
SERVICE_STATUS_ORDER = ("FINISH", "PRORATE", "SVC_INSTALLED", "FAB", "PREP")
NO_PROGRESS = "No Progress Yet"
NOT_APPLICABLE = "N/A"


def stage_label(code: str) -> str:
    if code == "PRORATE":
        return "Prorate"
    return STAGES_BY_CODE[code].label
