"""Ekspor laporan ke file Excel BARU (XlsxWriter). Tidak pernah menimpa file sumber.

Sheet bulanan & Progress Monitoring ditulis dengan formula Excel (beserta nilai cache)
mengikuti struktur workbook referensi, sehingga laporan tetap "hidup" di Excel.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name, xl_rowcol_to_cell

from . import reports
from .engine import ACTUAL, FORECAST
from .repository import Repository
from .stages import MATERIAL_STAGES, PRORATE_CALC_COL, PRORATE_COL, SERVICE_STAGES

FIRST = 12  # baris (1-based) data pertama, sama dengan workbook referensi


def _c(col: str) -> int:
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n - 1


class _Fmt:
    def __init__(self, wb):
        base = {"font_name": "Arial", "font_size": 9, "valign": "vcenter"}
        mk = lambda **k: wb.add_format({**base, **k})
        self.title = mk(bold=True, font_size=14)
        self.bold = mk(bold=True)
        self.text = mk(border=1, text_wrap=True)
        self.text_b = mk(border=1, text_wrap=True, bold=True, bg_color="#EEF2F7")
        self.hdr = mk(border=1, bold=True, align="center", text_wrap=True, bg_color="#1F4E79", font_color="white")
        self.hdr2 = mk(border=1, bold=True, align="center", text_wrap=True, bg_color="#D9E2F3")
        self.pct = mk(border=1, num_format="0.0000%")
        self.pct_b = mk(border=1, num_format="0.0000%", bold=True, bg_color="#EEF2F7")
        self.pct_hdr = mk(border=1, num_format="0%", align="center", bold=True, bg_color="#D9E2F3")
        self.date = mk(border=1, num_format="dd-mm-yyyy", align="center")
        self.frac = mk(border=1, num_format="0.00%", align="center", bg_color="#FFF2CC")
        self.center = mk(border=1, align="center")
        self.forecast = mk(bold=True, font_color="#C55A11")
        self.cell = mk(border=1)
        self.date_plain = mk(num_format="mmm-yy", border=1, align="center", bold=True, bg_color="#D9E2F3")


def export_excel(repo: Repository, pid: int, dest: str | Path, source_file: str | Path | None = None) -> Path:
    dest = Path(dest)
    if dest.suffix.lower() != ".xlsx":
        dest = dest.with_suffix(".xlsx")
    if source_file is not None and Path(source_file).resolve() == dest.resolve():
        raise ValueError("Ekspor tidak boleh menimpa file sumber.")
    proj = dict(repo.project(pid))
    calc = repo.calculator(pid)
    periods = reports.period_infos(repo, pid)
    rows = reports.structure(repo, pid)
    wb = xlsxwriter.Workbook(str(dest))
    f = _Fmt(wb)
    _info_sheet(wb, f, proj, repo, pid, periods)
    rownum: dict[int, int] = {}
    sheet_names: dict[int, str] = {}
    for p in periods:
        name = f"Prog {p.label}"[:31]
        sheet_names[p.key] = name
        rownum = _month_sheet(wb, f, proj, name, p, reports.progress_sheet(repo, pid, p.key, calc))
    pm_total_row = _monitoring_sheet(wb, f, proj, rows, periods, sheet_names, rownum,
                                     reports.monitoring_table(repo, pid, calc))
    _curve_sheet(wb, f, proj, reports.curve(repo, pid, calc), periods, pm_total_row)
    wb.close()
    return dest


def _header_block(ws, f, proj, title):
    ws.write("C3", title, f.title)
    for i, (lbl, key) in enumerate((("Pekerjaan", "project_name"), ("Lokasi", "location"),
                                    ("Project Owner", "project_owner"))):
        ws.write(4 + i, 2, lbl, f.bold)
        ws.write(4 + i, 4, ":")
        ws.write(4 + i, 5, proj.get(key) or "")


def _info_sheet(wb, f, proj, repo, pid, periods):
    ws = wb.add_worksheet("Informasi Proyek")
    ws.set_column("B:B", 26)
    ws.set_column("C:C", 80)
    ws.write("B2", "Informasi Proyek", f.title)
    fields = [("Nama Pekerjaan", "project_name"), ("Lokasi", "location"), ("Project Owner", "project_owner"),
              ("Kontraktor", "contractor"), ("No. Kontrak", "contract_number"), ("Jangka Waktu", "duration"),
              ("Tanggal Mulai", "start_date"), ("Tanggal Selesai", "end_date"), ("File Sumber", "source_file")]
    r = 3
    for lbl, key in fields:
        ws.write(r, 1, lbl, f.text_b)
        ws.write(r, 2, proj.get(key) or "", f.text)
        r += 1
    mw, sw = repo.weight_totals(pid)
    for lbl, v in (("Bobot Material", mw), ("Bobot Jasa", sw), ("Total Bobot", mw + sw)):
        ws.write(r, 1, lbl, f.text_b)
        ws.write_number(r, 2, v, f.pct)
        r += 1
    r += 1
    ws.write(r, 1, "Periode Monitoring", f.bold)
    r += 1
    for h, col in (("Periode", 1), ("Rentang / Status", 2)):
        ws.write(r, col, h, f.hdr)
    for p in periods:
        r += 1
        ws.write(r, 1, p.label, f.text)
        ws.write(r, 2, f"{p.start:%d-%m-%Y} s/d {p.end:%d-%m-%Y} — "
                       f"{'Realisasi (Actual)' if p.status == ACTUAL else 'Proyeksi (Forecast)'}"
                       f"{' — terkunci' if p.is_locked else ''}", f.text)
    ws.write(r + 2, 1, f"Diekspor {datetime.now():%d-%m-%Y %H:%M} dari Project Progress Monitor.")


def _month_sheet(wb, f, proj, name, p, srows):
    ws = wb.add_worksheet(name)
    ws.set_column("A:B", 1.5)
    ws.set_column("C:C", 7)
    ws.set_column("D:D", 55)
    ws.set_column("E:H", None, None, {"hidden": True})
    ws.set_column("I:I", 6)
    ws.set_column("J:L", 11)
    ws.set_column("M:M", 1.5)
    ws.set_column("N:O", 14)
    ws.set_column("P:P", 1.5)
    ws.set_column("Q:AA", 10.5)
    ws.set_column("AB:AB", 1.5)
    ws.set_column("AC:AP", 10.5)
    title = f"Monitoring Bulan {p.label}"
    if p.status == FORECAST:
        title += " (PROYEKSI)"
    _header_block(ws, f, proj, title)
    ws.write("C8", f"Periode {p.start:%d-%m-%Y} s/d {p.end:%d-%m-%Y}", f.forecast if p.status == FORECAST else f.bold)
    # baris 8: bobot tahap
    for st in MATERIAL_STAGES + SERVICE_STAGES:
        ws.write_number(7, _c(st.excel_col), st.weight, f.pct_hdr)
    ws.write(7, _c(PRORATE_COL), "Manually", f.hdr2)
    # baris 9-10: judul
    for col, txt in (("C", "No"), ("D", "Uraian Pekerjaan"), ("I", "Satuan"), ("L", "Total Bobot"),
                     ("N", "Status Material"), ("O", "Status Jasa"), ("AP", "Cumm Progress")):
        ws.merge_range(f"{col}9:{col}10", txt, f.hdr)
    ws.merge_range("J9:K9", "Bobot Kontrak", f.hdr)
    ws.write("J10", "Material", f.hdr)
    ws.write("K10", "Jasa", f.hdr)
    ws.merge_range("Q9:V9", "Procurement Work Step", f.hdr)
    ws.merge_range("W9:AA9", "Construction Work Step", f.hdr)
    ws.merge_range("AC9:AO9", "Realisasi Bobot", f.hdr)
    for st in MATERIAL_STAGES + SERVICE_STAGES:
        ws.write(9, _c(st.excel_col), st.label, f.hdr)
        ws.write(9, _c(st.calc_col), st.label, f.hdr)
    ws.write(9, _c(PRORATE_COL), "Prorate", f.hdr)
    ws.write(9, _c(PRORATE_CALC_COL), "Prorate", f.hdr)
    ws.write("AI10", "Material", f.hdr)
    ws.write("AO10", "Jasa", f.hdr)
    ws.freeze_panes(10, 4)

    r = FIRST - 1  # 0-based
    rownum: dict[int, int] = {}
    group_rows: list[int] = []
    sum_cols = ["J", "K", "L", "AI", "AO", "AP"]

    for sr in srows:
        tr = sr.row
        rownum[tr.id] = r + 1
        if tr.kind == "group":
            group_rows.append(r)
            ws.write(r, 2, tr.number or "", f.text_b)
            ws.write(r, 3, tr.description or "", f.text_b)
            r += 1
            continue
        bold = tr.kind == "header"
        ws.write(r, 2, tr.number or "", f.text_b if bold else f.text)
        ws.write(r, 3, ("   " * max(tr.depth - 1, 0)) + (tr.description or ""), f.text_b if bold else f.text)
        if tr.kind == "item":
            n = r + 1
            ws.write(r, 8, tr.unit or "", f.center)
            ws.write_number(r, 9, tr.material_weight, f.pct)
            ws.write_number(r, 10, tr.service_weight, f.pct)
            ws.write_formula(r, 11, f"=SUM(J{n}:K{n})", f.pct, tr.weight)
            ws.write_formula(r, 13, f'=IF($J{n}=0,"N/A",IF(V{n}>0,$V$10,IF(U{n}>0,$U$10,IF(T{n}>0,$T$10,'
                                    f'IF(S{n}>0,$S$10,IF(R{n}>0,$R$10,IF(Q{n}>0,$Q$10,"No Progress Yet")))))))',
                             f.center, sr.material_status)
            ws.write_formula(r, 14, f'=IF($K{n}=0,"N/A",IF(AA{n}>0,$AA$10,IF(Z{n}>0,$Z$10,IF(Y{n}>0,$Y$10,'
                                    f'IF(X{n}>0,$X$10,IF(W{n}>0,$W$10,"No Progress Yet"))))))',
                             f.center, sr.service_status)
            for st in MATERIAL_STAGES + SERVICE_STAGES:
                d = sr.dates.get(st.code)
                if d:
                    ws.write_datetime(r, _c(st.excel_col), datetime(d.year, d.month, d.day), f.date)
                else:
                    ws.write_blank(r, _c(st.excel_col), None, f.date)
                wcol = "$J" if st.category == "material" else "$K"
                ws.write_formula(r, _c(st.calc_col), f"=IF({st.excel_col}{n}>0,{wcol}{n}*{st.excel_col}$8,0)",
                                 f.pct, sr.by_stage.get(st.code, 0.0))
            if sr.prorate > 0:
                if sr.prorate_expr:
                    ws.write_formula(r, _c(PRORATE_COL), f"={sr.prorate_expr}", f.frac, sr.prorate)
                else:
                    ws.write_number(r, _c(PRORATE_COL), sr.prorate, f.frac)
            else:
                ws.write_blank(r, _c(PRORATE_COL), None, f.frac)
            ws.write_formula(r, _c(PRORATE_CALC_COL), f"=IF(Z{n}>0,$K{n}*$Z{n},0)", f.pct,
                             sr.by_stage.get("PRORATE", 0.0))
            ws.write_formula(r, _c("AI"), f"=SUM(AC{n}:AH{n})", f.pct, sr.material)
            ws.write_formula(r, _c("AO"), f"=SUM(AJ{n}:AN{n})", f.pct, sr.service)
            ws.write_formula(r, _c("AP"), f"=AI{n}+AO{n}", f.pct, sr.total)
        r += 1
    # baris grup: SUM rentang baris di bawahnya + nilai cache
    srows_by_row = {rownum[s.row.id]: s for s in srows}
    for g in group_rows:
        g_end = next((x for x in group_rows if x > g), r)
        items = [srows_by_row[x + 1] for x in range(g + 1, g_end) if srows_by_row.get(x + 1) and srows_by_row[x + 1].row.kind == "item"]
        vals = {"J": sum(s.row.material_weight for s in items), "K": sum(s.row.service_weight for s in items),
                "L": sum(s.row.weight for s in items), "AI": sum(s.material for s in items),
                "AO": sum(s.service for s in items), "AP": sum(s.total for s in items)}
        for col in sum_cols:
            ws.write_formula(g, _c(col), f"=SUM({col}{g + 2}:{col}{g_end})", f.pct_b, vals[col])
    # total
    r += 1
    ws.write(r, 3, "Total", f.text_b)
    all_items = [s for s in srows if s.row.kind == "item"]
    tot = {"J": sum(s.row.material_weight for s in all_items), "K": sum(s.row.service_weight for s in all_items),
           "L": sum(s.row.weight for s in all_items), "AI": sum(s.material for s in all_items),
           "AO": sum(s.service for s in all_items), "AP": sum(s.total for s in all_items)}
    for col in sum_cols:
        refs = ",".join(f"{col}{g + 1}" for g in group_rows) or "0"
        ws.write_formula(r, _c(col), f"=SUM({refs})", f.pct_b, tot[col])
    rownum[-1] = r + 1  # baris total
    return rownum


def _monitoring_sheet(wb, f, proj, rows, periods, sheet_names, rownum, table):
    ws = wb.add_worksheet("Progress Monitoring")
    ws.set_column("A:B", 1.5)
    ws.set_column("C:C", 7)
    ws.set_column("D:D", 55)
    ws.set_column("E:H", None, None, {"hidden": True})
    ws.set_column("I:I", 6)
    ws.set_column("J:L", 11)
    ws.set_column("M:M", 1.5)
    _header_block(ws, f, proj, "Monitoring Bulanan")
    ws.merge_range("C9:C11", "No", f.hdr)
    ws.merge_range("D9:D11", "Uraian Pekerjaan", f.hdr)
    ws.merge_range("I9:I11", "Satuan", f.hdr)
    ws.merge_range("J9:K10", "Bobot Kontrak", f.hdr)
    ws.write("J11", "Material", f.hdr)
    ws.write("K11", "Jasa", f.hdr)
    ws.merge_range("L9:L11", "Total Bobot", f.hdr)
    ws.freeze_panes(11, 4)
    start_col = _c("N")
    block = 7
    sub = ("Kumulatif s/d Bulan Lalu", "Bulan Ini", "Kumulatif s/d Bulan Ini")
    for bi, p in enumerate(periods):
        c0 = start_col + bi * block
        ws.set_column(c0, c0 + 5, 12)
        ws.set_column(c0 + 6, c0 + 6, 1.5)
        ws.write_number(7, c0 + 5, bi + 1)
        lbl = ("Realisasi " if p.status == ACTUAL else "Proyeksi ") + p.label
        ws.merge_range(8, c0, 8, c0 + 5, lbl, f.hdr)
        for k, s in enumerate(sub):
            ws.merge_range(9, c0 + 2 * k, 9, c0 + 2 * k + 1, s, f.hdr2)
            ws.write(10, c0 + 2 * k, "Presentasi Total Tiap Jenis Pekerjaan (%)", f.hdr2)
            ws.write(10, c0 + 2 * k + 1, "Prestasi thd Kontrak (%)", f.hdr2)
    ws.set_row(10, 48)
    r = FIRST  # 0-based -> baris 13 (offset +1 seperti workbook referensi)
    group_rows = []
    pm_row: dict[int, int] = {}
    for tr in rows:
        pm_row[tr.id] = r + 1
        is_g = tr.kind in ("group", "header")
        tf, pf = (f.text_b, f.pct_b) if is_g else (f.text, f.pct)
        ws.write(r, 2, tr.number or "", tf)
        ws.write(r, 3, ("   " * max(tr.depth - 1, 0)) + (tr.description or ""), tf)
        if tr.kind == "group":
            group_rows.append(r)
        if tr.kind == "item":
            n = r + 1
            ws.write(r, 8, tr.unit or "", f.center)
            ws.write_number(r, 9, tr.material_weight, pf)
            ws.write_number(r, 10, tr.service_weight, pf)
            ws.write_formula(r, 11, f"=SUM(J{n}:K{n})", pf, tr.weight)
        for bi, p in enumerate(periods):
            cell = table.cells.get((tr.id, p.key))
            if cell is None:
                continue
            c0 = start_col + bi * block
            n = r + 1
            L = f"$L{n}"
            cum_c = xl_rowcol_to_cell(r, c0 + 5)
            cumpct_c = xl_rowcol_to_cell(r, c0 + 4)
            if tr.kind == "item":
                src = f"='{sheet_names[p.key]}'!AP{rownum[tr.id]}"
                ws.write_formula(r, c0 + 5, src, pf, cell.cum)
                ws.write_formula(r, c0 + 4, f"=IF({L}=0,0,{cum_c}/{L})", pf, cell.pct(cell.cum) or 0)
                if bi == 0:
                    ws.write_number(r, c0, 0, pf)
                    ws.write_number(r, c0 + 1, 0, pf)
                else:
                    pc = start_col + (bi - 1) * block
                    ws.write_formula(r, c0, f"={xl_rowcol_to_cell(r, pc + 4)}", pf, cell.pct(cell.cum_prev) or 0)
                    ws.write_formula(r, c0 + 1, f"={xl_rowcol_to_cell(r, pc + 5)}", pf, cell.cum_prev)
                ws.write_formula(r, c0 + 2, f"={cumpct_c}-{xl_rowcol_to_cell(r, c0)}", pf,
                                 cell.pct(cell.this_period) or 0)
                ws.write_formula(r, c0 + 3, f"={cum_c}-{xl_rowcol_to_cell(r, c0 + 1)}", pf, cell.this_period)
            else:
                # grup/header: nilai (jumlah item turunan) + % terhadap bobot kelompok
                for k, v in enumerate((cell.cum_prev, cell.this_period, cell.cum)):
                    ws.write_number(r, c0 + 2 * k + 1, v, pf)
                    pct = cell.pct(v)
                    if pct is not None:
                        ws.write_number(r, c0 + 2 * k, pct, pf)
        if tr.kind in ("group", "header") and tr.weight:
            ws.write_number(r, 9, tr.material_weight, pf)
            ws.write_number(r, 10, tr.service_weight, pf)
            ws.write_number(r, 11, tr.weight, pf)
        r += 1
    r += 1
    total_row = r + 1
    ws.write(r, 3, "Total", f.text_b)
    items = [tr for tr in rows if tr.kind == "item"]
    for col, v in ((9, sum(t.material_weight for t in items)), (10, sum(t.service_weight for t in items)),
                   (11, sum(t.weight for t in items))):
        refs = ",".join(xl_rowcol_to_cell(g, col) for g in group_rows)
        ws.write_formula(r, col, f"=SUM({refs})", f.pct_b, v)
    for bi, p in enumerate(periods):
        c0 = start_col + bi * block
        t = table.totals[p.key]
        for k, v in ((1, t.cum_prev), (3, t.this_period), (5, t.cum)):
            col = c0 + k
            refs = ",".join(xl_rowcol_to_cell(g, col) for g in group_rows)
            ws.write_formula(r, col, f"=SUM({refs})", f.pct_b, v)
    return total_row


def _curve_sheet(wb, f, proj, points, periods, pm_total_row):
    ws = wb.add_worksheet("Kurva S (Bulanan)")
    ws.write("B2", "MONITORING TIME SCHEDULE — KURVA S", f.title)
    ws.write("B3", proj.get("project_name") or "")
    ws.write("B4", f"No. Kontrak: {proj.get('contract_number') or '-'}   Jangka Waktu: {proj.get('duration') or '-'}")
    ws.set_column("B:B", 34)
    ws.set_column(2, 2 + len(points), 11)
    labels = ["Bulan", "Progres Rencana Bulanan", "Kumulatif Rencana", "Aktual Bulanan",
              "Kumulatif Aktual", "Kumulatif Proyeksi", "Deviasi (Aktual - Rencana)", "Leading / Lagging"]
    top = 6
    for i, lbl in enumerate(labels):
        ws.write(top + i, 1, lbl, f.hdr if i == 0 else f.text_b)
    for j, p in enumerate(points):
        c = 2 + j
        y, m = divmod(p.period_key, 100)
        ws.write_datetime(top, c, datetime(y, m, 1), f.date_plain)
        if p.plan is not None:
            ws.write_number(top + 1, c, p.plan, f.pct)
        else:
            ws.write_blank(top + 1, c, None, f.pct)
        colL = xl_col_to_name(c)
        prevL = xl_col_to_name(c - 1)
        if p.plan_cum is not None:
            fml = f"={colL}{top + 2}" if j == 0 else f"={prevL}{top + 3}+{colL}{top + 2}"
            ws.write_formula(top + 2, c, fml, f.pct, p.plan_cum)
        if p.actual is not None:
            ws.write_number(top + 3, c, p.actual, f.pct)
        else:
            ws.write_blank(top + 3, c, None, f.pct)
        if p.actual_cum is not None:
            ws.write_number(top + 4, c, p.actual_cum, f.pct)
        else:
            ws.write_formula(top + 4, c, "=NA()", f.pct, "#N/A")  # tidak digambar sebagai nol
        if p.forecast_cum is not None:
            ws.write_number(top + 5, c, p.forecast_cum, f.pct)
        else:
            ws.write_formula(top + 5, c, "=NA()", f.pct, "#N/A")
        if p.deviation is not None:
            ws.write_formula(top + 6, c, f"={colL}{top + 5}-{colL}{top + 3}", f.pct, p.deviation)
            ws.write_formula(top + 7, c, f'=IF({colL}{top + 7}>=0,"Leading","Lagging")', f.center, p.status)
        else:
            ws.write_blank(top + 6, c, None, f.pct)
            ws.write_blank(top + 7, c, None, f.center)
    n = len(points)
    if n:
        last = 2 + n - 1
        chart = wb.add_chart({"type": "line"})
        cats = ["Kurva S (Bulanan)", top, 2, top, last]
        chart.add_series({"name": "Rencana Kumulatif", "categories": cats,
                          "values": ["Kurva S (Bulanan)", top + 2, 2, top + 2, last],
                          "line": {"color": "#7F7F7F", "width": 2.25}, "marker": {"type": "circle", "size": 4}})
        chart.add_series({"name": "Aktual Kumulatif", "categories": cats,
                          "values": ["Kurva S (Bulanan)", top + 4, 2, top + 4, last],
                          "line": {"color": "#1F77B4", "width": 2.75}, "marker": {"type": "square", "size": 5}})
        chart.add_series({"name": "Proyeksi Kumulatif", "categories": cats,
                          "values": ["Kurva S (Bulanan)", top + 5, 2, top + 5, last],
                          "line": {"color": "#ED7D31", "width": 2.25, "dash_type": "dash"},
                          "marker": {"type": "triangle", "size": 5}})
        chart.set_title({"name": "Kurva S — Rencana vs Aktual"})
        chart.set_x_axis({"num_format": "mmm-yy", "date_axis": False})
        chart.set_y_axis({"num_format": "0%", "min": 0, "max": 1, "major_gridlines": {"visible": True,
                          "line": {"color": "#E0E0E0"}}})
        chart.set_legend({"position": "bottom"})
        chart.show_na_as_empty_cell()
        chart.set_size({"width": 900, "height": 420})
        ws.insert_chart(top + 10, 1, chart)
    ws.write(top + 9, 1, "Catatan: Aktual Bulanan = Kumulatif ini - Kumulatif lalu. Leading bila deviasi >= 0. "
                         "Proyeksi tidak dicampur dengan aktual.")
