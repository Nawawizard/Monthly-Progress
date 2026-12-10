import pytest
from openpyxl import load_workbook

from progress_monitor.exporter import export_excel


def test_7_export(imported, tmp_path, workbook_path):
    repo, res = imported
    out = export_excel(repo, res.project_id, tmp_path / "laporan.xlsx", source_file=workbook_path)
    wb = load_workbook(out)  # formula
    names = wb.sheetnames
    assert names[0] == "Informasi Proyek"
    for s in ("Prog Oktober 2026", "Prog November 2026", "Prog Desember 2026", "Prog Januari 2027",
              "Progress Monitoring", "Kurva S (Bulanan)"):
        assert s in names
    ws = wb["Prog Desember 2026"]
    assert ws["AP13"].value == "=AI13+AO13"
    assert ws["Z13"].value == "=14/95"
    wv = load_workbook(out, data_only=True)
    d = wv["Prog Desember 2026"]
    tot_row = next(r for r in range(12, d.max_row + 1) if d.cell(r, 4).value == "Total")
    assert d[f"AP{tot_row}"].value == pytest.approx(0.150441084827137, abs=1e-12)
    assert d[f"L{tot_row}"].value == pytest.approx(1.0, abs=1e-12)
    assert d["AP13"].value == pytest.approx(0.000506410047414379, abs=1e-15)


def test_export_has_chart(imported, tmp_path):
    import zipfile
    repo, res = imported
    out = export_excel(repo, res.project_id, tmp_path / "laporan.xlsx")
    with zipfile.ZipFile(out) as z:
        assert any(n.startswith("xl/charts/chart") for n in z.namelist())


def test_export_refuses_source(imported, tmp_path):
    repo, res = imported
    src = tmp_path / "src.xlsx"
    src.write_bytes(b"x")
    with pytest.raises(ValueError):
        export_excel(repo, res.project_id, src, source_file=src)
