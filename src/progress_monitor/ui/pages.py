"""Halaman Dashboard, Progress Monitoring, Kurva S, Proyek & Periode, Riwayat."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from .. import reports
from ..engine import ACTUAL, FORECAST, ValidationError
from ..repository import Repository
from . import icons, theme
from .widgets import (
    AccentBar, BarCanvas, Card, CurveCanvas, DonutCanvas, FrozenColumns, Panel, Tile, confirm, error, info,
    legend_row, muted, short_label,
)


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
    t.verticalHeader().setDefaultSectionSize(28)
    t.setAlternatingRowColors(True)
    t.setWordWrap(False)
    return t


class Page(QWidget):
    """Halaman standar: satu panel putih berisi baris kontrol (header) dan konten."""

    def __init__(self, repo: Repository, title: str, parent=None, with_panel: bool = True):
        super().__init__(parent)
        self.setObjectName("page")
        self.repo = repo
        self.pid: int | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 10, 6)
        outer.setSpacing(14)
        self.outer = outer
        if with_panel:
            self.panel = Panel(with_shadow=False)
            outer.addWidget(self.panel, 1)
            self.lay = self.panel.body
        else:
            self.lay = outer
        self.header = QHBoxLayout()
        self.header.setSpacing(10)
        t = QLabel(title)
        t.setObjectName("cardTitle")
        self.header.addWidget(t)
        self.header.addStretch()
        self.lay.addLayout(self.header)

    def load(self, pid: int) -> None:
        self.pid = pid
        self.refresh()

    def refresh(self) -> None:  # pragma: no cover - diimplementasi subclass
        pass


PLAN_TEXT = "#C9605A"  # salmon gelap agar teks rencana tetap terbaca
C = int(Qt.AlignCenter)
R = int(Qt.AlignRight | Qt.AlignVCenter)


# ---------------------------------------------------------------- Dashboard
class DashboardPage(QScrollArea):
    """Dashboard bergaya kartu: KPI, status periode, progres per kelompok, Kurva S, komposisi, kelompok teratas."""

    def __init__(self, repo, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.pid = None
        self.setObjectName("pageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        body.setObjectName("scrollBody")
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(6, 4, 10, 16)
        lay.setSpacing(18)

        # KPI
        kpi = QHBoxLayout()
        kpi.setSpacing(18)
        self.c_actual = Card("Realisasi kumulatif", "trend", theme.NAVY)
        self.c_plan = Card("Rencana kumulatif", "target", theme.NAVY)
        self.c_dev = Card("Deviasi", "percent", theme.NAVY)
        self.c_fc = Card("Proyeksi kumulatif", "forecast", theme.CORAL)
        for c in (self.c_actual, self.c_plan, self.c_dev, self.c_fc):
            kpi.addWidget(c)
        lay.addLayout(kpi)

        # status periode + progres per kelompok
        row2 = QHBoxLayout()
        row2.setSpacing(18)
        self.status_panel = Panel("Status Periode")
        self.status_sub = QLabel("")
        self.status_sub.setObjectName("muted")
        self.status_panel.head.addWidget(self.status_sub)
        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.t_this = Tile("Progres periode ini")
        self.t_done = Tile("Item selesai")
        self.t_prog = Tile("Item berjalan")
        for t in (self.t_this, self.t_done, self.t_prog):
            tiles.addWidget(t)
        self.status_panel.body.addLayout(tiles)
        self.status_bar = AccentBar("Status Kurva S")
        self.status_panel.body.addWidget(self.status_bar)
        self.status_panel.body.addStretch()
        row2.addWidget(self.status_panel, 5)
        self.group_panel = Panel("Progres per Kelompok", "% terhadap bobot kelompok")
        self.group_chart = BarCanvas(figsize=(6, 2.6))
        self.group_chart.setMinimumHeight(230)
        self.group_panel.body.addWidget(self.group_chart)
        row2.addWidget(self.group_panel, 7)
        lay.addLayout(row2)

        # kurva s + komposisi
        row3 = QHBoxLayout()
        row3.setSpacing(18)
        self.curve_panel = Panel("Kurva S", "Rencana • Aktual • Proyeksi")
        self.chart = CurveCanvas(toolbar=False)
        self.chart.setMinimumHeight(320)
        self.curve_panel.body.addWidget(self.chart)
        row3.addWidget(self.curve_panel, 7)
        self.comp_panel = Panel("Komposisi Realisasi")
        comp = QHBoxLayout()
        self.legend_box = QVBoxLayout()
        self.legend_box.setSpacing(8)
        comp.addLayout(self.legend_box, 1)
        self.donut = DonutCanvas(figsize=(2.4, 2.4))
        self.donut.setFixedSize(230, 230)
        comp.addWidget(self.donut, 0, Qt.AlignVCenter)
        self.comp_panel.body.addLayout(comp)
        self.comp_panel.body.addStretch()
        row3.addWidget(self.comp_panel, 5)
        lay.addLayout(row3)

        # kelompok teratas + pekerjaan belum selesai
        row4 = QHBoxLayout()
        row4.setSpacing(18)
        self.top_panel = Panel("Kelompok Pekerjaan Teratas", "s/d periode realisasi terakhir")
        self.top_row = QHBoxLayout()
        self.top_row.setSpacing(12)
        self.top_panel.body.addLayout(self.top_row)
        row4.addWidget(self.top_panel, 5)
        self.unf_panel = Panel("Pekerjaan Belum Selesai", with_shadow=False)
        self.unf_count = QLabel("")
        self.unf_count.setObjectName("muted")
        self.unf_panel.head.addWidget(self.unf_count)
        self.unf = _readonly_table(["No", "Uraian", "Bobot", "Progres"])
        self.unf.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.unf.setMinimumHeight(240)
        self.unf.setShowGrid(False)
        self.unf_panel.body.addWidget(self.unf)
        row4.addWidget(self.unf_panel, 7)
        lay.addLayout(row4)

    def load(self, pid):
        self.pid = pid
        self.refresh()

    def refresh(self):
        d = reports.dashboard(self.repo, self.pid)
        la = d.last_actual
        if la:
            self.c_actual.set(reports.fmt_pct(d.actual_cum, 2), f"s/d {la.label}", theme.NAVY)
        else:
            self.c_actual.set("-", "Belum ada periode realisasi")
        self.c_plan.set(reports.fmt_pct(d.plan_cum, 2), f"Kontrak s/d {la.label}" if la else "")
        pos = (d.deviation or 0) >= 0
        col = theme.LEADING if pos else theme.LAGGING
        self.c_dev.set((("+" if pos else "") + reports.fmt_pct(d.deviation, 2)) if d.deviation is not None else "-",
                       d.status or "", col if d.deviation is not None else None)
        self.c_dev.tile.setStyleSheet(f"background: {col if d.deviation is not None else theme.NAVY};"
                                      "border-radius: 14px;")
        fcp = [p for p in reports.period_infos(self.repo, self.pid) if p.status == FORECAST]
        self.c_fc.set(reports.fmt_pct(d.forecast_cum, 2) if d.forecast_cum is not None else "-",
                      f"s/d {fcp[-1].label}" if fcp else "Tidak ada periode proyeksi",
                      theme.CORAL if d.forecast_cum is not None else None)

        lp = d.last_period
        self.status_sub.setText(f"{la.label} • {_tgl(la.start)} – {_tgl(la.end, True)}" if la else "")
        self.t_this.set(reports.fmt_pct(d.actual_this, 2) if d.actual_this is not None else "-", theme.NAVY)
        self.t_done.set(f"{d.items_done}")
        self.t_prog.set(f"{d.items_progress}")
        if d.status:
            self.status_bar.set(d.status, f"Deviasi {reports.fmt_pct(d.deviation, 2)} vs rencana", col)
        else:
            self.status_bar.set("-", "Belum ada data", theme.MUTED)

        labels = [g.number or "" for g, _a, _f in d.groups]
        series = [("Realisasi", [a for _g, a, _f in d.groups], theme.NAVY)]
        if any(f is not None for _g, _a, f in d.groups):
            series.append(("Proyeksi", [f or 0 for _g, _a, f in d.groups], theme.CORAL))
        self.group_chart.plot(labels, series)
        self.group_chart.setToolTip("\n".join(f"{g.number}. {g.description}: {reports.fmt_pct(a, 2)}"
                                               for g, a, _f in d.groups))

        self.chart.plot(d.points)

        while self.legend_box.count():
            it = self.legend_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        tot = d.total_weight or 1
        rest = max(tot - d.material_done - d.service_done, 0)
        items = [(theme.CORAL, "Material", d.material_done, f"dari bobot {reports.fmt_pct(d.material_weight, 1)}"),
                 (theme.NAVY, "Jasa", d.service_done, f"dari bobot {reports.fmt_pct(d.service_weight, 1)}"),
                 (theme.SALMON, "Sisa pekerjaan", rest, "belum terealisasi")]
        for color, lbl, v, sub in items:
            self.legend_box.addWidget(legend_row(color, lbl, reports.fmt_pct(v / tot, 2), sub))
        self.legend_box.addStretch()
        self.donut.plot([d.material_done, d.service_done, rest], [theme.CORAL, theme.NAVY, theme.SALMON],
                        reports.fmt_pct((d.material_done + d.service_done) / tot, 1), "terealisasi")

        while self.top_row.count():
            it = self.top_row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        top = sorted(d.groups, key=lambda x: -x[1])[:3]
        for (g, a, _f), color in zip(top, theme.SERIES):
            self.top_row.addWidget(_group_card(g, a, color))
        if not top:
            self.top_row.addWidget(muted("Belum ada data."))

        self.unf_count.setText(f"{len(d.unfinished)} item")
        rows = sorted(d.unfinished, key=lambda x: -x[0].weight)
        self.unf.setRowCount(len(rows))
        for i, (r, pct) in enumerate(rows):
            self.unf.setItem(i, 0, _item(r.number))
            self.unf.setItem(i, 1, _item(r.description, tip=r.description))
            self.unf.setItem(i, 2, _item(reports.fmt_pct(r.weight, 3), align=R))
            self.unf.setItem(i, 3, _item(reports.fmt_pct(pct, 1), align=R,
                                         color=theme.NAVY if pct > 0 else theme.MUTED, bold=pct > 0))
        self.unf.resizeColumnToContents(0)


def _tgl(d, year: bool = False) -> str:
    from .widgets import BULAN_SINGKAT
    return f"{d.day} {BULAN_SINGKAT[d.month - 1]}" + (f" {d.year}" if year else "")


def _group_card(g, pct: float, color: str) -> QFrame:
    f = QFrame()
    f.setStyleSheet(f"QFrame#gcard {{ background: {color}; border-radius: 14px; }}"
                    "QFrame#gcard QLabel { color: white; background: transparent; }")
    f.setObjectName("gcard")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(12, 14, 12, 12)
    lay.setSpacing(4)
    badge = QLabel(g.number or "")
    badge.setAlignment(Qt.AlignCenter)
    badge.setFixedSize(40, 40)
    badge.setStyleSheet("background: rgba(255,255,255,0.25); border-radius: 20px; font-weight: 700;"
                        "font-size: 11pt;")
    lay.addWidget(badge, 0, Qt.AlignHCenter)
    name = QLabel(g.description or "")
    name.setWordWrap(True)
    name.setAlignment(Qt.AlignCenter)
    name.setStyleSheet("font-weight: 600; font-size: 8pt;")
    name.setMinimumHeight(34)
    lay.addWidget(name)
    v = QLabel(reports.fmt_pct(pct, 1))
    v.setAlignment(Qt.AlignCenter)
    v.setStyleSheet("font-weight: 700; font-size: 15pt;")
    lay.addWidget(v)
    sub = QLabel("Realisasi")
    sub.setAlignment(Qt.AlignCenter)
    sub.setStyleSheet("font-size: 7.5pt;")
    lay.addWidget(sub)
    pill = QLabel(f"Bobot {reports.fmt_pct(g.weight, 1)}")
    pill.setAlignment(Qt.AlignCenter)
    pill.setStyleSheet("background: rgba(255,255,255,0.22); border-radius: 8px; padding: 5px; font-weight: 600;"
                       "font-size: 8pt;")
    lay.addWidget(pill)
    return f


# ------------------------------------------------------- Progress Monitoring
class MonitoringPage(Page):
    def __init__(self, repo, parent=None):
        super().__init__(repo, "Progress Monitoring", parent)
        self.view_cb = QComboBox()
        for lbl, key in (("Per item pekerjaan", "item"), ("Per kelompok pekerjaan", "group"),
                         ("Total proyek", "total")):
            self.view_cb.addItem(lbl, key)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cari nomor / uraian…")
        self.search.addAction(icons.icon("search", theme.MUTED), QLineEdit.LeadingPosition)
        self.search.setMinimumWidth(220)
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
            tag = "Real." if p.status == ACTUAL else "Proy."
            cols += [f"{tag} {short_label(p.key)}\n{s}" for s in sub]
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
        super().__init__(repo, "Kurva S — Rencana vs Aktual", parent)
        self.lay.addWidget(muted("Rencana = jadwal kontrak (tidak berubah saat periode bertambah). Aktual = Progress "
                                 "Monitoring periode berstatus Actual. Proyeksi digambar terpisah (garis putus-putus). "
                                 "Gunakan toolbar untuk zoom / pan / simpan gambar."))
        self.chart = CurveCanvas()
        self.chart.setMinimumHeight(260)
        self.lay.addWidget(self.chart, 3)
        self.table_panel = Panel("Tabel Kurva S", with_shadow=False)
        self.table = _readonly_table([])
        self.table.setShowGrid(False)
        self.table_panel.body.addWidget(self.table)
        self.table_panel.setMinimumHeight(190)
        self.outer.addWidget(self.table_panel, 2)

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
            colors = [PLAN_TEXT, PLAN_TEXT, theme.ACTUAL, theme.ACTUAL, theme.FORECAST,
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
        save.setMaximumWidth(260)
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
        tabs.addTab(w3, "Daftar Pekerjaan && Bobot")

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
