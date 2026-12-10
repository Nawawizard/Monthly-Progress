"""Halaman Input Progres: tabel pekerjaan dengan date picker per tahap & input Prorate."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from PySide6.QtCore import QAbstractTableModel, QDate, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPushButton, QStyledItemDelegate, QTableView, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from .. import reports
from ..engine import ACTUAL, FORECAST, ValidationError
from ..periods import Period
from ..repository import Repository, parse_fraction
from ..stages import INPUT_COLUMNS, STAGES_BY_CODE, stage_label
from . import icons, theme
from .widgets import FrozenColumns, Panel, confirm, error, muted

FIXED = ["No", "Uraian Pekerjaan", "Bobot Mat.", "Bobot Jasa"]
TAIL = ["Realisasi Item", "Kum. thd Kontrak", "Bulan Ini"]
STAGE_COL0 = len(FIXED)
COLS = FIXED + [("Prorate" if c == "PRORATE" else stage_label(c)) for c in INPUT_COLUMNS] + TAIL
CODE_AT = {STAGE_COL0 + i: c for i, c in enumerate(INPUT_COLUMNS)}
PRORATE_COLUMN = STAGE_COL0 + INPUT_COLUMNS.index("PRORATE")
TAIL0 = STAGE_COL0 + len(INPUT_COLUMNS)


@dataclass
class Entry:
    date: date
    period_key: int
    period_label: str


@dataclass
class CellState:
    shown: date | float | None = None
    kind: str = ""      # "this" | "past" | "forecast" | "later" | ""
    tip: str = ""


def qdate(d: date) -> QDate:
    return QDate(d.year, d.month, d.day)


def pydate(q: QDate) -> date:
    return date(q.year(), q.month(), q.day())


class ProgressModel(QAbstractTableModel):
    message = Signal(str, bool)  # teks, is_error
    changed = Signal()

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.pid: int | None = None
        self.period: reports.PeriodInfo | None = None
        self.rows: list[reports.SheetRow] = []
        self.cells: dict[tuple[int, str], CellState] = {}
        self.monitor: dict[int, reports.MonitoringCell] = {}
        self._entries: dict[tuple[int, str, str], Entry] = {}
        self._prorate_entries: dict[tuple[int, str], list[tuple[int, str, float, str | None]]] = {}

    # ------------------------------------------------------------- loading
    def load(self, pid: int, period: reports.PeriodInfo) -> None:
        self.beginResetModel()
        self.pid, self.period = pid, period
        self._compute()
        self.endResetModel()

    def refresh(self) -> None:
        if self.pid is None:
            return
        self._compute()
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(COLS) - 1))
        self.changed.emit()

    def _compute(self) -> None:
        repo, pid, P = self.repo, self.pid, self.period
        calc = repo.calculator(pid)
        self.rows = reports.progress_sheet(repo, pid, P.key, calc)
        mrows = calc.monitoring_rows(P.key)
        self.monitor = {i: reports.MonitoringCell(m.cum_prev, m.this_period, m.cum, m.weight) for i, m in mrows.items()}
        self._entries.clear()
        for r in repo.conn.execute(
                "SELECT s.work_item_id, s.stage_code, s.stage_date, s.data_type, p.period_key, p.period_label "
                "FROM stage_entries s JOIN periods p ON p.id=s.report_period_id WHERE s.project_id=?", (pid,)):
            self._entries[(r[0], r[1], r[3])] = Entry(date.fromisoformat(r[2]), r[4], r[5])
        self._prorate_entries.clear()
        for r in repo.conn.execute(
                "SELECT r.work_item_id, r.data_type, p.period_key, p.period_label, r.fraction, r.expression "
                "FROM prorate_entries r JOIN periods p ON p.id=r.period_id WHERE r.project_id=? "
                "ORDER BY p.period_key", (pid,)):
            self._prorate_entries.setdefault((r[0], r[1]), []).append((r[2], r[3], r[4], r[5]))
        self.cells.clear()
        forecast = P.status == FORECAST
        statuses = calc.period_status
        for sr in self.rows:
            if sr.row.kind != "item":
                continue
            iid = sr.row.id
            for code in STAGES_BY_CODE:
                a = self._entries.get((iid, code, ACTUAL))
                f = self._entries.get((iid, code, FORECAST))
                st = CellState()
                if a and a.period_key <= P.key:
                    st = CellState(a.date, "this" if a.period_key == P.key else "past",
                                   f"Realisasi, dilaporkan pada periode {a.period_label}")
                elif forecast and f and f.period_key <= P.key and statuses.get(f.period_key) == FORECAST:
                    st = CellState(f.date, "forecast", f"Proyeksi (periode {f.period_label})")
                elif a:
                    st = CellState(a.date, "later", f"Dilaporkan pada periode {a.period_label} "
                                                    "(belum dihitung di periode ini)")
                self.cells[(iid, code)] = st
            # prorate
            st = CellState(sr.prorate if sr.prorate > 0 else None)
            src = None
            for dt in ((ACTUAL, FORECAST) if forecast else (ACTUAL,)):
                for (k, lbl, fr, ex) in self._prorate_entries.get((iid, dt), []):
                    if k <= P.key and (dt == ACTUAL or statuses.get(k) == FORECAST):
                        if src is None or k >= src[0]:
                            src = (k, lbl, fr, ex, dt)
            if src:
                k, lbl, fr, ex, dt = src
                st.kind = ("forecast" if dt == FORECAST else ("this" if k == P.key else "past"))
                st.tip = (f"{'Proyeksi' if dt == FORECAST else 'Realisasi'} Prorate {ex or f'{fr:.4%}'}, "
                          f"diinput pada periode {lbl}" + ("" if k == P.key else " (dibawa ke periode ini)"))
            self.cells[(iid, "PRORATE")] = st

    # ----------------------------------------------------------------- Qt API
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLS[section]
        if orientation == Qt.Horizontal and role == Qt.ToolTipRole and section in CODE_AT:
            code = CODE_AT[section]
            if code == "PRORATE":
                return "Prorate (Jasa) – fraksi manual, mis. 14/95, 15% atau 0,15. Kosongkan = hapus input periode ini."
            s = STAGES_BY_CODE[code]
            return f"{'Material' if s.category == 'material' else 'Jasa'} – bobot tahap {s.weight:.0%}"
        return None

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        sr = self.rows[index.row()]
        if sr.row.kind == "item" and index.column() in CODE_AT:
            f |= Qt.ItemIsEditable
        return f

    def data(self, index, role=Qt.DisplayRole):
        sr = self.rows[index.row()]
        tr = sr.row
        c = index.column()
        if role == Qt.UserRole:
            return sr
        if role in (Qt.DisplayRole, Qt.EditRole):
            if c == 0:
                return tr.number or ""
            if c == 1:
                return ("    " * max(tr.depth - 1, 0)) + (tr.description or "")
            if c == 2:
                return reports.fmt_pct(tr.material_weight, 4) if (tr.kind != "note" and tr.material_weight) else ""
            if c == 3:
                return reports.fmt_pct(tr.service_weight, 4) if (tr.kind != "note" and tr.service_weight) else ""
            if tr.kind != "item":
                return ""
            if c in CODE_AT:
                st = self.cells.get((tr.id, CODE_AT[c]))
                if st is None or st.shown is None:
                    return "" if role == Qt.DisplayRole else None
                if CODE_AT[c] == "PRORATE":
                    if role == Qt.EditRole:
                        return sr.prorate_expr or f"{st.shown * 100:.4g}%"
                    return (sr.prorate_expr + " = " if sr.prorate_expr else "") + reports.fmt_pct(st.shown, 2)
                return st.shown.strftime("%d-%m-%Y") if role == Qt.DisplayRole else st.shown
            m = self.monitor.get(tr.id)
            if c == TAIL0:
                return reports.fmt_pct(m.pct(m.cum), 2) if m and m.weight else "-"
            if c == TAIL0 + 1:
                return reports.fmt_pct(m.cum, 6) if m else ""
            if c == TAIL0 + 2:
                return reports.fmt_pct(m.this_period, 6) if m and abs(m.this_period) > 1e-15 else ""
        if role == Qt.TextAlignmentRole and c >= 2:
            return int(Qt.AlignCenter)
        if role == Qt.FontRole:
            if tr.kind in ("group", "header"):
                fnt = QFont()
                fnt.setBold(True)
                return fnt
            if tr.kind == "item" and c in CODE_AT:
                st = self.cells.get((tr.id, CODE_AT[c]))
                if st and st.kind == "later":
                    fnt = QFont()
                    fnt.setItalic(True)
                    return fnt
        if role == Qt.ForegroundRole:
            if tr.kind == "note":
                return QBrush(QColor(theme.MUTED))
            if tr.kind == "item" and c in CODE_AT:
                st = self.cells.get((tr.id, CODE_AT[c]))
                if st and st.kind == "later":
                    return QBrush(QColor("#A0A7B0"))
                if st and st.kind == "forecast":
                    return QBrush(QColor("#A04000"))
            if c == TAIL0 + 2 and tr.kind == "item":
                m = self.monitor.get(tr.id)
                if m and m.this_period < -1e-15:
                    return QBrush(QColor(theme.LAGGING))
        if role == Qt.BackgroundRole:
            if tr.kind == "group":
                return QBrush(QColor(theme.GROUP_BG))
            if tr.kind == "header":
                return QBrush(QColor(theme.HEADER_BG))
            if tr.kind == "item" and c in CODE_AT:
                code = CODE_AT[c]
                s = STAGES_BY_CODE.get(code)
                w = (tr.material_weight if s and s.category == "material" else tr.service_weight)
                st = self.cells.get((tr.id, code))
                if st and st.kind == "this":
                    return QBrush(QColor(theme.THIS_PERIOD_BG))
                if st and st.kind == "forecast":
                    return QBrush(QColor(theme.FORECAST_BG))
                if w == 0:
                    return QBrush(QColor(theme.ZERO_BG))
        if role == Qt.ToolTipRole:
            if c == 1:
                return tr.description
            if tr.kind == "item" and c in CODE_AT:
                st = self.cells.get((tr.id, CODE_AT[c]))
                return st.tip if st and st.tip else None
        return None

    # ------------------------------------------------------------------ edit
    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        sr = self.rows[index.row()]
        code = CODE_AT.get(index.column())
        if code is None or sr.row.kind != "item":
            return False
        ok = self.apply(sr.row.id, code, value)
        return ok

    def apply(self, item_id: int, code: str, value, refresh: bool = True, interactive: bool = True,
              allow_locked: bool = False) -> bool:
        """Simpan satu nilai. value: date | None (stage) / str | None (prorate)."""
        P = self.period
        if P.is_locked and not allow_locked:
            if not interactive or not confirm(None, "Periode terkunci",
                                              f"Periode {P.label} terkunci. Tetap simpan perubahan?"):
                return False
            allow_locked = True
        dt = FORECAST if P.status == FORECAST else ACTUAL
        try:
            if code == "PRORATE":
                text = (value or "").strip() if isinstance(value, str) else value
                if text in ("", None):
                    res = self.repo.set_prorate(item_id, P.id, None, data_type=dt, allow_locked=allow_locked)
                else:
                    frac, expr = parse_fraction(str(text))
                    res = self.repo.set_prorate(item_id, P.id, frac, expr, data_type=dt, allow_locked=allow_locked)
            else:
                res = self._apply_stage(item_id, code, value, dt, allow_locked, interactive)
                if res is None:
                    return False
        except (ValidationError, ValueError, PermissionError) as e:
            self.message.emit(str(e), True)
            return False
        self.message.emit(" • ".join(res.warnings) if res.warnings else "Tersimpan.", bool(res.warnings))
        if refresh:
            self.refresh()
        return True

    def _apply_stage(self, item_id, code, value, dt, allow_locked, interactive):
        P = self.period
        existing = self._entries.get((item_id, code, dt))
        if dt == FORECAST:
            a = self._entries.get((item_id, code, ACTUAL))
            if a and a.period_key <= P.key:
                raise ValidationError("Tahap ini sudah memiliki tanggal realisasi; ubah di periode Actual.")
        if value is None:
            if existing is None:
                return None
            if existing.period_key < P.key and interactive and not confirm(
                    None, "Hapus tanggal",
                    f"Tanggal ini dilaporkan pada periode {existing.period_label}. Menghapusnya akan mengubah "
                    "kumulatif periode tersebut dan sesudahnya. Lanjutkan?"):
                return None
            target = self.repo.period_by_key(self.pid, existing.period_key)["id"]
            return self.repo.set_stage_date(item_id, code, None, target, dt, allow_locked=True)
        if isinstance(value, QDate):
            value = pydate(value)
        report_key = min(existing.period_key, P.key) if existing else P.key
        if existing and existing.period_key < P.key:
            prev = self.repo.period_by_key(self.pid, existing.period_key)
            if prev["is_locked"] and not allow_locked:
                if not interactive or not confirm(None, "Periode terkunci",
                                                  f"Tanggal ini milik periode terkunci {prev['period_label']}. "
                                                  "Tetap ubah?"):
                    return None
                allow_locked = True
        target = self.repo.period_by_key(self.pid, report_key)["id"]
        return self.repo.set_stage_date(item_id, code, value, target, dt, allow_locked=allow_locked)

    def default_date(self) -> date:
        P = self.period.period
        t = date.today()
        return t if P.contains(t) else P.end_date


class DateDelegate(QStyledItemDelegate):
    def __init__(self, model: ProgressModel, parent=None):
        super().__init__(parent)
        self.model = model

    def createEditor(self, parent, option, index):
        if CODE_AT.get(index.column()) == "PRORATE":
            ed = QLineEdit(parent)
            ed.setPlaceholderText("14/95 atau 15%")
            return ed
        ed = QDateEdit(parent)
        ed.setCalendarPopup(True)
        ed.setDisplayFormat("dd-MM-yyyy")
        return ed

    def setEditorData(self, editor, index):
        val = index.data(Qt.EditRole)
        if isinstance(editor, QLineEdit):
            editor.setText(val or "")
            return
        d = val if isinstance(val, date) else self.model.default_date()
        editor.setDate(qdate(d))

    def setModelData(self, editor, model, index):
        if isinstance(editor, QLineEdit):
            model.setData(index, editor.text(), Qt.EditRole)
        else:
            model.setData(index, pydate(editor.date()), Qt.EditRole)


class FilterProxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = ""
        self.group_id: int | None = None
        self.mode = "all"
        self.show_notes = False

    def set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.invalidateFilter()
        self.layoutChanged.emit()

    def filterAcceptsRow(self, r, parent):
        m: ProgressModel = self.sourceModel()
        sr = m.rows[r]
        tr = sr.row
        if tr.kind == "note" and not self.show_notes:
            return False
        if self.group_id is not None and tr.group_id != self.group_id and tr.id != self.group_id:
            return False
        if self.text:
            hay = f"{tr.number or ''} {tr.description or ''}".lower()
            if self.text not in hay:
                return False
        if self.mode != "all":
            if tr.kind != "item":
                return False
            mon = m.monitor.get(tr.id)
            done = mon is not None and mon.weight > 0 and mon.cum >= mon.weight - 1e-12
            if self.mode == "unfinished" and done:
                return False
            if self.mode == "this_period" and not (mon and abs(mon.this_period) > 1e-15):
                return False
            if self.mode == "no_progress" and mon and mon.cum > 0:
                return False
            if self.mode == "material" and tr.material_weight == 0:
                return False
            if self.mode == "service" and tr.service_weight == 0:
                return False
            if self.mode == "prorate" and sr.prorate <= 0:
                return False
        return True


class ProgressTable(QTableView):
    def __init__(self, model: ProgressModel, parent=None):
        super().__init__(parent)
        self.src = model

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.state() != QAbstractItemView.EditingState:
            self.clear_selected()
            return
        super().keyPressEvent(e)

    def selected_editable(self) -> list[tuple[int, str]]:
        out = []
        for idx in self.selectionModel().selectedIndexes():
            s = self.model().mapToSource(idx)
            sr = self.src.rows[s.row()]
            code = CODE_AT.get(s.column())
            if code and sr.row.kind == "item":
                out.append((sr.row.id, code))
        return out

    def clear_selected(self):
        cells = self.selected_editable()
        if not cells:
            return
        if len(cells) > 1 and not confirm(self, "Hapus", f"Hapus isi {len(cells)} sel terpilih?"):
            return
        locked = False
        if len(cells) > 1 and self.src.period.is_locked:
            if not confirm(self, "Periode terkunci", "Periode terkunci. Tetap hapus?"):
                return
            locked = True
        for iid, code in cells:
            self.src.apply(iid, code, None, refresh=False, interactive=len(cells) == 1, allow_locked=locked)
        self.src.refresh()


class BulkDialog(QDialog):
    def __init__(self, parent, default: date, has_prorate: bool, has_dates: bool):
        super().__init__(parent)
        self.setWindowTitle("Isi banyak sel")
        lay = QVBoxLayout(self)
        self.date = QDateEdit(qdate(default))
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd-MM-yyyy")
        self.prorate = QLineEdit()
        self.prorate.setPlaceholderText("mis. 14/95 atau 15%")
        if has_dates:
            lay.addWidget(QLabel("Tanggal untuk semua sel tahap terpilih:"))
            lay.addWidget(self.date)
        if has_prorate:
            lay.addWidget(QLabel("Nilai Prorate untuk semua sel Prorate terpilih:"))
            lay.addWidget(self.prorate)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class HistoryDialog(QDialog):
    def __init__(self, parent, repo: Repository, item_id: int):
        super().__init__(parent)
        it = repo.work_item(item_id)
        self.setWindowTitle(f"Riwayat — {it['item_number'] or ''} {it['description'][:60]}")
        self.resize(820, 420)
        lay = QVBoxLayout(self)
        rows = repo.history(item_id)
        t = QTableWidget(len(rows), 4)
        t.setHorizontalHeaderLabels(["Waktu", "Aksi", "Nilai Lama", "Nilai Baru"])
        for i, r in enumerate(rows):
            for j, k in enumerate(("timestamp", "action", "old_value", "new_value")):
                t.setItem(i, j, QTableWidgetItem(r[k] or ""))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(t)
        if not rows:
            lay.addWidget(muted("Belum ada perubahan tercatat untuk item ini."))


class InputPage(QWidget):
    data_changed = Signal()

    def __init__(self, repo: Repository, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.repo = repo
        self.pid: int | None = None
        self.periods: list[reports.PeriodInfo] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 10, 6)
        panel = Panel(with_shadow=False)
        outer.addWidget(panel, 1)
        lay = panel.body
        top = QHBoxLayout()
        title = QLabel("Input Progres per Tahap")
        title.setObjectName("cardTitle")
        top.addWidget(title)
        top.addStretch()
        top.addWidget(QLabel("Periode:"))
        self.period_cb = QComboBox()
        self.period_cb.setMinimumWidth(220)
        top.addWidget(self.period_cb)
        lay.addLayout(top)
        self.period_info = muted("")
        lay.addWidget(self.period_info)

        self.bulk_btn = QPushButton("Isi sel terpilih…")
        self.bulk_btn.setObjectName("primary")
        self.clear_btn = QPushButton("Hapus isi sel")
        self.hist_btn = QPushButton("Riwayat item")
        for b in (self.bulk_btn, self.clear_btn, self.hist_btn):
            top.insertWidget(top.count() - 2, b)
        top.insertSpacing(top.count() - 2, 12)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cari nomor / uraian pekerjaan…")
        self.search.addAction(icons.icon("search", theme.MUTED), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(180)
        bar.addWidget(self.search, 3)
        self.group_cb = QComboBox()
        self.group_cb.setMinimumWidth(150)
        bar.addWidget(self.group_cb, 3)
        self.mode_cb = QComboBox()
        for label, key in (("Semua baris", "all"), ("Item belum selesai", "unfinished"),
                           ("Ada progres periode ini", "this_period"), ("Belum ada progres", "no_progress"),
                           ("Item Material", "material"), ("Item Jasa", "service"), ("Item ber-Prorate", "prorate")):
            self.mode_cb.addItem(label, key)
        bar.addWidget(self.mode_cb, 2)
        self.cols_cb = QComboBox()
        for label, key in (("Kolom: semua tahap", "all"), ("Kolom: Material", "material"),
                           ("Kolom: Jasa + Prorate", "service")):
            self.cols_cb.addItem(label, key)
        bar.addWidget(self.cols_cb, 2)
        self.notes_cb = QCheckBox("Uraian rinci")
        self.notes_cb.setToolTip("Tampilkan baris uraian rinci (tanpa bobot)")
        bar.addWidget(self.notes_cb)
        lay.addLayout(bar)

        self.model = ProgressModel(repo, self)
        self.proxy = FilterProxy(self)
        self.proxy.setSourceModel(self.model)
        self.table = ProgressTable(self.model)
        self.table.setModel(self.proxy)
        self.table.setItemDelegate(DateDelegate(self.model, self.table))
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed |
                                   QAbstractItemView.AnyKeyPressed)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setWordWrap(False)
        h = self.table.horizontalHeader()
        h.setDefaultSectionSize(84)
        self.table.setColumnWidth(0, 50)
        self.table.setColumnWidth(1, 330)
        self.table.setColumnWidth(PRORATE_COLUMN, 118)
        for c in (TAIL0, TAIL0 + 1, TAIL0 + 2):
            self.table.setColumnWidth(c, 108)
        h.setMinimumSectionSize(40)
        lay.addWidget(self.table, 1)
        self.frozen = FrozenColumns(self.table, 2)

        legend = QHBoxLayout()
        for color, txt in ((theme.THIS_PERIOD_BG, "Diinput pada periode ini"),
                           (theme.FORECAST_BG, "Proyeksi (Forecast)"),
                           (theme.ZERO_BG, "Bobot sisi ini 0"),
                           ("#FFFFFF", "Abu-abu miring = dilaporkan di periode sesudahnya")):
            sw = QLabel("  ")
            sw.setFixedSize(16, 14)
            sw.setStyleSheet(f"background:{color}; border:1px solid {theme.BORDER}; border-radius: 4px;")
            legend.addWidget(sw)
            lbl = muted(txt)
            lbl.setWordWrap(False)
            legend.addWidget(lbl)
            legend.addSpacing(12)
        legend.addStretch()
        lay.addLayout(legend)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)

        self.period_cb.currentIndexChanged.connect(self._period_changed)
        self.search.textChanged.connect(lambda t: self.proxy.set(text=t.strip().lower()))
        self.group_cb.currentIndexChanged.connect(lambda _: self.proxy.set(group_id=self.group_cb.currentData()))
        self.mode_cb.currentIndexChanged.connect(lambda _: self.proxy.set(mode=self.mode_cb.currentData()))
        self.notes_cb.toggled.connect(lambda v: self.proxy.set(show_notes=v))
        self.cols_cb.currentIndexChanged.connect(self._columns)
        self.bulk_btn.clicked.connect(self._bulk)
        self.clear_btn.clicked.connect(self.table.clear_selected)
        self.hist_btn.clicked.connect(self._history)
        self.model.message.connect(self._show_msg)
        self.model.changed.connect(self.data_changed)

    def load(self, pid: int, select_key: int | None = None) -> None:
        self.pid = pid
        cur = select_key or (self.period_cb.currentData() if self.periods else None)
        self.periods = reports.period_infos(self.repo, pid)
        self.period_cb.blockSignals(True)
        self.period_cb.clear()
        for p in self.periods:
            tag = "Realisasi" if p.status == ACTUAL else "Proyeksi"
            self.period_cb.addItem(f"{p.label} — {tag}{' 🔒' if p.is_locked else ''}", p.key)
        keys = [p.key for p in self.periods]
        if cur in keys:
            self.period_cb.setCurrentIndex(keys.index(cur))
        else:
            actual = [i for i, p in enumerate(self.periods) if p.status == ACTUAL]
            self.period_cb.setCurrentIndex(actual[-1] if actual else len(keys) - 1)
        self.period_cb.blockSignals(False)
        self.group_cb.blockSignals(True)
        self.group_cb.clear()
        self.group_cb.addItem("Semua kelompok pekerjaan", None)
        for g in self.repo.work_items(pid, ("group",)):
            self.group_cb.addItem(f"{g['item_number']}. {g['description']}", g["id"])
        self.group_cb.blockSignals(False)
        self.proxy.group_id = None
        self._period_changed()

    def _period_changed(self, *_):
        if not self.periods or self.period_cb.currentIndex() < 0:
            return
        p = self.periods[self.period_cb.currentIndex()]
        self.model.load(self.pid, p)
        status = ("REALISASI (Actual)" if p.status == ACTUAL else
                  "PROYEKSI (Forecast) — input disimpan sebagai data proyeksi, terpisah dari realisasi")
        lock = " • Periode terkunci: perubahan memerlukan konfirmasi." if p.is_locked else ""
        self.period_info.setText(f"Periode {p.label}: {p.start:%d-%m-%Y} s/d {p.end:%d-%m-%Y} • {status}{lock}. "
                                 "Klik dua kali / ketik pada sel tahap untuk memilih tanggal; Delete untuk menghapus.")
        self.period_info.setStyleSheet(f"color: {theme.FORECAST};" if p.status == FORECAST else "")
        self.msg.setText("")

    def _columns(self, *_):
        mode = self.cols_cb.currentData()
        for col, code in CODE_AT.items():
            cat = "service" if code == "PRORATE" else STAGES_BY_CODE[code].category
            self.table.setColumnHidden(col, mode != "all" and cat != mode)
        self.table.setColumnHidden(2, mode == "service")
        self.table.setColumnHidden(3, mode == "material")
        self.frozen.sync()

    def _show_msg(self, text: str, warn: bool):
        color = theme.LAGGING if warn else theme.LEADING
        self.msg.setStyleSheet(f"color: {color};")
        self.msg.setText(text)
        win = self.window()
        if hasattr(win, "statusBar"):
            win.statusBar().showMessage(text, 8000)

    def _bulk(self):
        cells = self.table.selected_editable()
        if not cells:
            error(self, "Isi sel", "Pilih satu atau beberapa sel tahap / Prorate terlebih dahulu "
                                   "(Ctrl/Shift + klik untuk memilih banyak).")
            return
        has_pr = any(c == "PRORATE" for _, c in cells)
        has_dt = any(c != "PRORATE" for _, c in cells)
        dlg = BulkDialog(self, self.model.default_date(), has_pr, has_dt)
        if dlg.exec() != QDialog.Accepted:
            return
        locked = self.model.period.is_locked
        if locked and not confirm(self, "Periode terkunci", "Periode terkunci. Tetap simpan?"):
            return
        errors, warns = [], []
        for iid, code in cells:
            v = dlg.prorate.text() if code == "PRORATE" else pydate(dlg.date.date())
            if code == "PRORATE" and not v.strip():
                continue
            ok = self.model.apply(iid, code, v, refresh=False, interactive=False, allow_locked=locked)
            if not ok:
                errors.append(f"{self.repo.work_item(iid)['item_number']} {stage_label(code)}: {self.msg.text()}")
            elif self.msg.text() != "Tersimpan.":
                warns.append(self.msg.text())
        self.model.refresh()
        summary = f"{len(cells) - len(errors)} sel tersimpan."
        if errors:
            summary += f" {len(errors)} gagal: " + " | ".join(errors[:5])
        elif warns:
            summary += " Peringatan: " + " | ".join(sorted(set(warns))[:3])
        self._show_msg(summary, bool(errors or warns))

    def _history(self):
        idx = self.table.currentIndex()
        if not idx.isValid():
            error(self, "Riwayat", "Pilih baris item terlebih dahulu.")
            return
        sr = self.model.rows[self.proxy.mapToSource(idx).row()]
        if sr.row.kind != "item":
            error(self, "Riwayat", "Pilih baris item berbobot.")
            return
        HistoryDialog(self, self.repo, sr.row.id).exec()
