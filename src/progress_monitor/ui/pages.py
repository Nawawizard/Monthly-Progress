"""Halaman Dashboard, Progress Monitoring, Kurva S, Proyek & Periode, Riwayat."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLineEdit, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from .. import reports
from ..engine import ACTUAL, FORECAST, ValidationError
from ..repository import Repository
from . import theme
from .widgets import Card, CurveCanvas, FrozenColumns, confirm, error, info, muted, page_title


def _item(text, bold=False, color=None, bg=None, align=None, tip=None) -> QTableWidgetItem:
    it = QTableWidgetItem("" if text is None else str(text))
    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
    if bold:
        f = QFont()
        f.setBold(True)
        it.setFont(f)
    if color:
        it.setForeground(QBrush(QColor(color)))
    if bg:
        it.setBackground(QBrush(QColor(bg)))
    if align is not None:
        it.setTextAlignment(align)
    if tip:
        it.setToolTip(tip)
    return it


def _readonly_table(cols: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(24)
    t.setAlternatingRowColors(True)
    t.setWordWrap(False)
    return t


class Page(QWidget):
    def __init__(self, repo: Repository, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.repo = repo
        self.pid: int | None = None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(18, 14, 18, 10)
        self.header = QHBoxLayout()
        self.header.addWidget(page_title(title))
        self.header.addStretch()
        self.lay.addLayout(self.header)

    def load(self, pid: int) -> None:
        self.pid = pid
        self.refresh()

    def refresh(self) -> None:  # pragma: no cover - diimplementasi subclass
        pass


C = int(Qt.AlignCenter)
R = int(Qt.AlignRight | Qt.AlignVCenter)


# ---------------------------------------------------------------- Dashboard
class DashboardPage(Page):
    def __init__(self, repo, parent=None):
        super().__init__(repo, "Dashboard", parent)
        self.project_lbl = muted("")
        self.lay.addWidget(self.project_lbl)
        grid = QGridLayout()
        self.c_weight = Card("Total bobot kontrak")
        self.c_actual = Card("Realisasi kumulatif terakhir")
        self.c_this = Card("Progres periode terakhir")
        self.c_plan = Card("Rencana kumulatif")
        self.c_dev = Card("Deviasi")
        self.c_status = Card("Status")
        self.c_period = Card("Periode monitoring terakhir")
        self.c_fc = Card("Proyeksi kumulatif")
        cards = [self.c_weight, self.c_actual, self.c_this, self.c_plan, self.c_dev, self.c_status,
                 self.c_period, self.c_fc]
        for i, c in enumerate(cards):
            grid.addWidget(c, i // 4, i % 4)
        self.lay.addLayout(grid)
        split = QSplitter(Qt.Horizontal)
        self.chart = CurveCanvas(toolbar=False)
        split.addWidget(self.chart)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.unf_lbl = muted("Pekerjaan belum selesai")
        rl.addWidget(self.unf_lbl)
        self.unf = _readonly_table(["No", "Uraian", "Bobot", "Progres item"])
        self.unf.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        rl.addWidget(self.unf)
        split.addWidget(right)
        split.setSizes([700, 480])
        self.lay.addWidget(split, 1)

    def refresh(self):
        d = reports.dashboard(self.repo, self.pid)
        p = d.project
        self.project_lbl.setText(f"<b>{p['project_name']}</b> — {p.get('location') or ''} • Owner: "
                                 f"{p.get('project_owner') or '-'} • No. Kontrak: {p.get('contract_number') or '-'}")
        self.c_weight.set(reports.fmt_pct(d.total_weight, 2), "Material + Jasa")
        if d.last_actual:
            self.c_actual.set(reports.fmt_pct(d.actual_cum, 2), f"s/d {d.last_actual.label} (Actual)", theme.ACTUAL)
            self.c_this.set(reports.fmt_pct(d.actual_this, 2), f"Progres {d.last_actual.label}", theme.ACTUAL)
        else:
            self.c_actual.set("-", "Belum ada periode realisasi")
            self.c_this.set("-")
        self.c_plan.set(reports.fmt_pct(d.plan_cum, 2), "Rencana kontrak pada periode yang sama", theme.PLANNED)
        col = theme.LEADING if (d.deviation or 0) >= 0 else theme.LAGGING
        self.c_dev.set(reports.fmt_pct(d.deviation, 2) if d.deviation is not None else "-",
                       "Aktual − Rencana", col if d.deviation is not None else None)
        self.c_status.set(d.status or "-", "Leading bila deviasi ≥ 0", col if d.status else None)
        if d.last_period:
            lp = d.last_period
            self.c_period.set(lp.label, f"{lp.start:%d-%m-%Y} s/d {lp.end:%d-%m-%Y} • "
                                        f"{'Actual' if lp.status == ACTUAL else 'Forecast'}")
        self.c_fc.set(reports.fmt_pct(d.forecast_cum, 2) if d.forecast_cum is not None else "-",
                      "Periode proyeksi terakhir", theme.FORECAST if d.forecast_cum is not None else None)
        self.chart.plot(d.points)
        self.unf_lbl.setText(f"Pekerjaan belum selesai ({len(d.unfinished)} item)")
        rows = sorted(d.unfinished, key=lambda x: -x[0].weight)
        self.unf.setRowCount(len(rows))
        for i, (r, pct) in enumerate(rows):
            self.unf.setItem(i, 0, _item(r.number))
            self.unf.setItem(i, 1, _item(r.description, tip=r.description))
            self.unf.setItem(i, 2, _item(reports.fmt_pct(r.weight, 4), align=R))
            self.unf.setItem(i, 3, _item(reports.fmt_pct(pct, 1), align=R))
        self.unf.resizeColumnToContents(0)


# ------------------------------------------------------- Progress Monitoring
class MonitoringPage(Page):
    def __init__(self, repo, parent=None):
        super().__init__(repo, "Progress Monitoring", parent)
        self.view_cb = QComboBox()
        for lbl, key in (("Per item pekerjaan", "item"), ("Per kelompok pekerjaan", "group"),
                         ("Total proyek", "total")):
            self.view_cb.addItem(lbl, key)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cari…")
        self.search.setClearButtonEnabled(True)
        self.header.addWidget(self.search)
        self.header.addWidget(self.view_cb)
        self.lay.addWidget(muted("Kumulatif s/d Bulan Lalu • Bulan Ini • Kumulatif s/d Bulan Ini, masing-masing "
                                 "sebagai Presentasi Total Tiap Jenis Pekerjaan (%) dan Prestasi thd Kontrak (%). "
                                 "Dihitung langsung dari database."))
        self.table = _readonly_table([])
        self.lay.addWidget(self.table, 1)
        self.frozen = FrozenColumns(self.table, 2)
        self.view_cb.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self._filter)

    def refresh(self):
        t = reports.monitoring_table(self.repo, self.pid)
        mode = self.view_cb.currentData()
        sub = ["Kum. Lalu\n% Jenis", "Kum. Lalu\n% Kontrak", "Bulan Ini\n% Jenis", "Bulan Ini\n% Kontrak",
               "Kum. Ini\n% Jenis", "Kum. Ini\n% Kontrak"]
        cols = ["No", "Uraian Pekerjaan", "Bobot\nMaterial", "Bobot\nJasa", "Total\nBobot"]
        for p in t.periods:
            tag = "Realisasi" if p.status == ACTUAL else "Proyeksi"
            cols += [f"{tag} {p.label}\n{s}" for s in sub]
        if mode == "item":
            rows = [r for r in t.rows if r.kind in ("group", "header", "item")]
        elif mode == "group":
            rows = [r for r in t.rows if r.kind == "group"]
        else:
            rows = []
        tbl = self.table
        tbl.clear()
        tbl.setColumnCount(len(cols))
        tbl.setHorizontalHeaderLabels(cols)
        tbl.setRowCount(len(rows) + 1)
        for i, r in enumerate(rows):
            bg = theme.GROUP_BG if r.kind == "group" else (theme.HEADER_BG if r.kind == "header" else None)
            bold = r.kind != "item"
            tbl.setItem(i, 0, _item(r.number, bold, bg=bg))
            tbl.setItem(i, 1, _item(("    " * max(r.depth - 1, 0)) + (r.description or ""), bold, bg=bg,
                                    tip=r.description))
            for j, v in enumerate((r.material_weight, r.service_weight, r.weight)):
                tbl.setItem(i, 2 + j, _item(reports.fmt_pct(v, 4) if r.weight else "", bold, bg=bg, align=R))
            for b, p in enumerate(t.periods):
                cell = t.cells.get((r.id, p.key))
                if cell is None:
                    continue
                base = 5 + 6 * b
                pbg = bg or (theme.FORECAST_BG if p.status == FORECAST else None)
                for k, v in enumerate((cell.cum_prev, cell.this_period, cell.cum)):
                    pct = cell.pct(v)
                    color = theme.LAGGING if v < -1e-15 else None
                    tbl.setItem(i, base + 2 * k, _item(reports.fmt_pct(pct, 2) if pct is not None else "",
                                                       bold, color, pbg, R))
                    tbl.setItem(i, base + 2 * k + 1, _item(reports.fmt_pct(v, 4), bold, color, pbg, R))
        n = len(rows)
        tbl.setItem(n, 1, _item("TOTAL PROYEK", True, bg=theme.GROUP_BG))
        mw, sw = self.repo.weight_totals(self.pid)
        for j, v in enumerate((mw, sw, mw + sw)):
            tbl.setItem(n, 2 + j, _item(reports.fmt_pct(v, 4), True, bg=theme.GROUP_BG, align=R))
        for b, p in enumerate(t.periods):
            tot = t.totals[p.key]
            base = 5 + 6 * b
            for k, v in enumerate((tot.cum_prev, tot.this_period, tot.cum)):
                tbl.setItem(n, base + 2 * k + 1, _item(reports.fmt_pct(v, 4), True, bg=theme.GROUP_BG, align=R))
        tbl.setColumnWidth(0, 54)
        tbl.setColumnWidth(1, 360)
        for c in range(2, len(cols)):
            tbl.setColumnWidth(c, 104)
        tbl.horizontalHeader().setFixedHeight(62)
        self._filter()
        self.frozen.sync()

    def _filter(self):
        q = self.search.text().strip().lower()
        for i in range(self.table.rowCount()):
            a = self.table.item(i, 0)
            b = self.table.item(i, 1)
            hay = f"{a.text() if a else ''} {b.text() if b else ''}".lower()
            self.table.setRowHidden(i, bool(q) and q not in hay)
        self.frozen.sync()


# -------------------------------------------------------------------- Kurva S
class CurvePage(Page):
    def __init__(self, repo, parent=None):
        super().__init__(repo, "Kurva S", parent)
        self.lay.addWidget(muted("Rencana = jadwal kontrak (tidak berubah saat periode bertambah). Aktual = Progress "
                                 "Monitoring periode berstatus Actual. Proyeksi digambar terpisah (garis putus-putus). "
                                 "Gunakan toolbar untuk zoom / pan / simpan gambar."))
        split = QSplitter(Qt.Vertical)
        self.chart = CurveCanvas()
        split.addWidget(self.chart)
        self.table = _readonly_table([])
        split.addWidget(self.table)
        split.setSizes([520, 220])
        self.lay.addWidget(split, 1)

    def refresh(self):
        pts = reports.curve(self.repo, self.pid)
        self.chart.plot(pts)
        rows = ["Rencana bulanan", "Rencana kumulatif", "Aktual bulanan", "Aktual kumulatif",
                "Proyeksi kumulatif", "Deviasi", "Leading / Lagging"]
        t = self.table
        t.clear()
        t.setColumnCount(len(pts) + 1)
        t.setRowCount(len(rows))
        t.setHorizontalHeaderLabels([""] + [reports.period_label(p.period_key) for p in pts])
        for i, r in enumerate(rows):
            t.setItem(i, 0, _item(r, True))
        for j, p in enumerate(pts):
            vals = [p.plan, p.plan_cum, p.actual, p.actual_cum,
                    p.forecast_cum if p.actual_cum is None else None, p.deviation]
            colors = [theme.PLANNED, theme.PLANNED, theme.ACTUAL, theme.ACTUAL, theme.FORECAST,
                      (theme.LEADING if (p.deviation or 0) >= 0 else theme.LAGGING)]
            for i, (v, col) in enumerate(zip(vals, colors)):
                t.setItem(i, j + 1, _item(reports.fmt_pct(v, 2) if v is not None else "", color=col, align=R))
            if p.status:
                t.setItem(6, j + 1, _item(p.status, True, theme.LEADING if p.status == "Leading" else theme.LAGGING,
                                          align=C))
        t.setColumnWidth(0, 150)
        for c in range(1, len(pts) + 1):
            t.setColumnWidth(c, 118)


# --------------------------------------------------------- Proyek & Periode
class ProjectPage(Page):
    changed = Signal()

    FIELDS = [("project_name", "Nama pekerjaan"), ("location", "Lokasi"), ("project_owner", "Project owner"),
              ("contractor", "Kontraktor"), ("contract_number", "No. kontrak"), ("duration", "Jangka waktu"),
              ("start_date", "Tanggal mulai (YYYY-MM-DD)"), ("end_date", "Tanggal selesai (YYYY-MM-DD)")]

    def __init__(self, repo, parent=None):
        super().__init__(repo, "Master Proyek & Periode", parent)
        tabs = QTabWidget()
        self.lay.addWidget(tabs, 1)

        # --- info proyek
        w = QWidget()
        form = QFormLayout(w)
        self.edits: dict[str, QLineEdit] = {}
        for key, lbl in self.FIELDS:
            e = QLineEdit()
            self.edits[key] = e
            form.addRow(lbl, e)
        self.weights_lbl = muted("")
        form.addRow("Rekonsiliasi bobot", self.weights_lbl)
        save = QPushButton("Simpan informasi proyek")
        save.setObjectName("primary")
        save.clicked.connect(self._save_info)
        form.addRow("", save)
        tabs.addTab(w, "Informasi Proyek")

        # --- periode
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        bar = QHBoxLayout()
        self.add_btn = QPushButton("+ Tambah Periode")
        self.add_btn.setObjectName("primary")
        self.status_btn = QPushButton("Ubah status Actual/Forecast")
        self.lock_btn = QPushButton("Kunci / buka kunci")
        self.del_btn = QPushButton("Hapus periode terakhir")
        self.del_btn.setObjectName("danger")
        for b in (self.add_btn, self.status_btn, self.lock_btn, self.del_btn):
            bar.addWidget(b)
        bar.addStretch()
        v2.addLayout(bar)
        v2.addWidget(muted("Periode baru memakai master pekerjaan & bobot yang sama, membawa kumulatif periode lalu, "
                           "dan tidak membuat data realisasi baru. Saat periode Forecast diubah menjadi Actual, "
                           "data proyeksi periode tsb dipindahkan menjadi realisasi."))
        self.ptable = _readonly_table(["Periode", "Mulai", "Selesai", "Status", "Terkunci", "Kumulatif",
                                       "Progres periode"])
        self.ptable.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.ptable.setSelectionMode(QAbstractItemView.SingleSelection)
        self.ptable.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        v2.addWidget(self.ptable, 1)
        tabs.addTab(w2, "Periode Monitoring")

        # --- item & bobot
        w3 = QWidget()
        v3 = QVBoxLayout(w3)
        v3.addWidget(muted("Bobot kontrak per item (read-only; diimpor dari workbook). Bobot grup = jumlah item."))
        self.itable = _readonly_table(["No", "Uraian", "Satuan", "Bobot Material", "Bobot Jasa", "Total"])
        self.itable.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        v3.addWidget(self.itable, 1)
        tabs.addTab(w3, "Daftar Pekerjaan & Bobot")

        self.add_btn.clicked.connect(self._add_period)
        self.status_btn.clicked.connect(self._toggle_status)
        self.lock_btn.clicked.connect(self._toggle_lock)
        self.del_btn.clicked.connect(self._delete_period)

    def refresh(self):
        p = dict(self.repo.project(self.pid))
        for key, e in self.edits.items():
            e.setText(p.get(key) or "")
        mw, sw = self.repo.weight_totals(self.pid)
        ok = abs(mw + sw - 1) < 1e-9
        self.weights_lbl.setText(f"Material {reports.fmt_pct(mw, 6)} + Jasa {reports.fmt_pct(sw, 6)} = "
                                 f"{reports.fmt_pct(mw + sw, 6)} {'✔ sesuai kontrak (100%)' if ok else '⚠ tidak 100%'}")
        calc = self.repo.calculator(self.pid)
        self.periods = reports.period_infos(self.repo, self.pid)
        self.ptable.setRowCount(len(self.periods))
        for i, pi in enumerate(self.periods):
            col = theme.FORECAST if pi.status == FORECAST else theme.ACTUAL
            cum = calc.total_cumulative(pi.key)
            prev = calc.previous_key(pi.key)
            this = cum - (calc.total_cumulative(prev) if prev else 0)
            vals = [pi.label, f"{pi.start:%d-%m-%Y}", f"{pi.end:%d-%m-%Y}",
                    "Actual (Realisasi)" if pi.status == ACTUAL else "Forecast (Proyeksi)",
                    "Ya" if pi.is_locked else "", reports.fmt_pct(cum, 4), reports.fmt_pct(this, 4)]
            for j, v in enumerate(vals):
                self.ptable.setItem(i, j, _item(v, j == 0, col if j == 3 else None))
        rows = reports.structure(self.repo, self.pid)
        rows = [r for r in rows if r.kind in ("group", "header", "item")]
        self.itable.setRowCount(len(rows))
        for i, r in enumerate(rows):
            bold = r.kind != "item"
            bg = theme.GROUP_BG if r.kind == "group" else None
            self.itable.setItem(i, 0, _item(r.number, bold, bg=bg))
            self.itable.setItem(i, 1, _item(("    " * max(r.depth - 1, 0)) + (r.description or ""), bold, bg=bg))
            self.itable.setItem(i, 2, _item(r.unit, bg=bg))
            for j, v in enumerate((r.material_weight, r.service_weight, r.weight)):
                self.itable.setItem(i, 3 + j, _item(reports.fmt_pct(v, 6), bold, bg=bg, align=R))

    def _selected(self):
        rows = self.ptable.selectionModel().selectedRows()
        return self.periods[rows[0].row()] if rows else None

    def _save_info(self):
        vals = {k: (e.text().strip() or None) for k, e in self.edits.items()}
        if not vals["project_name"]:
            error(self, "Simpan", "Nama pekerjaan wajib diisi.")
            return
        self.repo.update_project(self.pid, **vals)
        info(self, "Simpan", "Informasi proyek tersimpan.")
        self.changed.emit()

    def _add_period(self):
        ps = reports.period_infos(self.repo, self.pid)
        nxt = ps[-1].period.next() if ps else None
        label = nxt.label if nxt else "periode berjalan"
        if not confirm(self, "Tambah Periode",
                       f"Tambah periode {label}"
                       + (f" ({nxt.start_date:%d-%m-%Y} s/d {nxt.end_date:%d-%m-%Y})" if nxt else "")
                       + " dengan status Forecast (Proyeksi)?\nStatus dapat diubah menjadi Actual kapan saja."):
            return
        try:
            self.repo.add_next_period(self.pid)
        except ValidationError as e:
            error(self, "Tambah Periode", str(e))
            return
        self.changed.emit()

    def _toggle_status(self):
        p = self._selected()
        if not p:
            error(self, "Status", "Pilih periode terlebih dahulu.")
            return
        new = ACTUAL if p.status == FORECAST else FORECAST
        msg = (f"Ubah {p.label} menjadi {'Actual (Realisasi)' if new == ACTUAL else 'Forecast (Proyeksi)'}?")
        if new == ACTUAL:
            msg += "\nData proyeksi yang diinput pada periode ini akan dipindahkan menjadi data realisasi."
        if not confirm(self, "Ubah status", msg):
            return
        self.repo.set_period_status(p.id, new)
        self.changed.emit()

    def _toggle_lock(self):
        p = self._selected()
        if not p:
            error(self, "Kunci", "Pilih periode terlebih dahulu.")
            return
        self.repo.set_period_locked(p.id, not p.is_locked)
        self.changed.emit()

    def _delete_period(self):
        ps = reports.period_infos(self.repo, self.pid)
        if not ps:
            return
        p = ps[-1]
        if p.is_locked:
            error(self, "Hapus", "Periode terakhir terkunci. Buka kunci terlebih dahulu.")
            return
        if not confirm(self, "Hapus periode",
                       f"Hapus periode {p.label}? Semua tanggal tahap dan Prorate yang dilaporkan pada periode "
                       "ini ikut terhapus. Tindakan ini tidak dapat dibatalkan (gunakan Backup bila ragu)."):
            return
        self.repo.delete_period(p.id)
        self.changed.emit()


# ------------------------------------------------------------------ Riwayat
class HistoryPage(Page):
    def __init__(self, repo, parent=None):
        super().__init__(repo, "Riwayat Perubahan & Log Impor", parent)
        tabs = QTabWidget()
        self.audit = _readonly_table(["Waktu", "No", "Uraian", "Aksi", "Nilai Lama", "Nilai Baru"])
        self.audit.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.logs = _readonly_table(["Waktu", "Level", "Kategori", "Pesan"])
        self.logs.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        tabs.addTab(self.audit, "Audit log")
        tabs.addTab(self.logs, "Log impor")
        self.lay.addWidget(tabs, 1)

    def refresh(self):
        rows = self.repo.project_history(self.pid)
        self.audit.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, k in enumerate(("timestamp", "item_number", "description", "action", "old_value", "new_value")):
                self.audit.setItem(i, j, _item(r[k], tip=r[k]))
        for c, w in enumerate((140, 60, 300, 160, 220, 220)):
            self.audit.setColumnWidth(c, w)
        logs = self.repo.import_logs(self.pid)
        self.logs.setRowCount(len(logs))
        for i, r in enumerate(logs):
            col = {"ERROR": theme.LAGGING, "WARN": theme.FORECAST}.get(r["level"])
            for j, k in enumerate(("timestamp", "level", "category", "message")):
                self.logs.setItem(i, j, _item(r[k], color=col if j == 1 else None, tip=r[k]))
        self.logs.resizeColumnToContents(0)
