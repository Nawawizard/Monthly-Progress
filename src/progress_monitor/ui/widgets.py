"""Widget bersama: kartu KPI, kanvas Kurva S, helper dialog."""
from __future__ import annotations

import matplotlib

matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QFrame, QLabel, QMessageBox, QVBoxLayout, QWidget  # noqa: E402

from ..engine import CurvePoint  # noqa: E402
from . import theme  # noqa: E402


BULAN_SINGKAT = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


def short_label(key: int) -> str:
    return f"{BULAN_SINGKAT[key % 100 - 1]} '{str(key // 100)[2:]}"


class Card(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        self.title = QLabel(title)
        self.title.setObjectName("cardTitle")
        self.value = QLabel("-")
        self.value.setObjectName("cardValue")
        self.sub = QLabel("")
        self.sub.setObjectName("muted")
        self.sub.setWordWrap(True)
        for w in (self.title, self.value, self.sub):
            lay.addWidget(w)

    def set(self, value: str, sub: str = "", color: str | None = None) -> None:
        self.value.setText(value)
        self.value.setStyleSheet(f"color: {color};" if color else "")
        self.sub.setText(sub)


class CurveCanvas(QWidget):
    """Grafik Kurva S (matplotlib) dengan toolbar zoom/pan."""

    def __init__(self, parent=None, toolbar: bool = True):
        super().__init__(parent)
        self.fig = Figure(figsize=(8, 4), dpi=100, facecolor="white")
        self.canvas = FigureCanvasQTAgg(self.fig)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if toolbar:
            lay.addWidget(NavigationToolbar2QT(self.canvas, self))
        lay.addWidget(self.canvas)

    def plot(self, points: list[CurvePoint], title: str = "Kurva S — Rencana vs Aktual") -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        if not points:
            ax.text(0.5, 0.5, "Belum ada data", ha="center", va="center", transform=ax.transAxes)
            self.canvas.draw_idle()
            return
        x = list(range(len(points)))
        labels = [short_label(p.period_key) for p in points]

        def series(attr):
            return [getattr(p, attr) if getattr(p, attr) is not None else float("nan") for p in points]

        plan = series("plan_cum")
        act = series("actual_cum")
        fc = series("forecast_cum")
        monthly_plan = [p.plan if p.plan is not None else 0 for p in points]
        monthly_act = [p.actual if p.actual is not None else 0 for p in points]
        ax.bar([i - 0.18 for i in x], monthly_plan, width=0.34, color=theme.PLANNED, alpha=0.25,
               label="Rencana bulanan")
        ax.bar([i + 0.18 for i in x], monthly_act, width=0.34, color=theme.ACTUAL, alpha=0.25,
               label="Aktual bulanan")
        ax.plot(x, plan, color=theme.PLANNED, lw=2, marker="o", ms=4, label="Rencana kumulatif")
        ax.plot(x, act, color=theme.ACTUAL, lw=2.6, marker="s", ms=5, label="Aktual kumulatif")
        if any(v == v for v in fc):  # ada nilai non-NaN
            ax.plot(x, fc, color=theme.FORECAST, lw=2, ls="--", marker="^", ms=5, label="Proyeksi kumulatif")
        for i, p in enumerate(points):
            if p.actual_cum is not None:
                ax.annotate(f"{p.actual_cum * 100:.2f}%", (i, p.actual_cum), textcoords="offset points",
                            xytext=(0, 8), ha="center", fontsize=8, color=theme.ACTUAL)
            elif p.forecast_cum is not None and p.forecast_cum == p.forecast_cum:
                ax.annotate(f"{p.forecast_cum * 100:.2f}%", (i, p.forecast_cum), textcoords="offset points",
                            xytext=(0, 8), ha="center", fontsize=8, color=theme.FORECAST)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=45 if len(points) > 9 else 0, fontsize=8,
                           ha="right" if len(points) > 9 else "center")
        ax.set_ylim(0, 1.05)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v * 100:.0f}%"))
        ax.grid(axis="y", color="#E6E6E6")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_title(title, fontsize=11, color=theme.PRIMARY, loc="left")
        ax.legend(loc="upper left", fontsize=8, frameon=False, ncol=2)
        self.fig.tight_layout()
        self.canvas.draw_idle()


def info(parent, title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


def error(parent, title: str, text: str) -> None:
    QMessageBox.critical(parent, title, text)


def confirm(parent, title: str, text: str) -> bool:
    return QMessageBox.question(parent, title, text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes


def page_title(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("pageTitle")
    return lbl


def muted(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("muted")
    lbl.setWordWrap(True)
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl


# ---------------------------------------------------------------------------
from PySide6.QtCore import QEvent, QObject  # noqa: E402
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView  # noqa: E402


class FrozenColumns(QObject):
    """Membekukan n kolom pertama sebuah QTableView/QTableWidget (pola contoh Qt 'frozencolumn')."""

    def __init__(self, view: QTableView, n: int):
        super().__init__(view)
        self.view, self.n = view, n
        f = self.frozen = QTableView(view)
        f.setModel(view.model())
        f.setSelectionModel(view.selectionModel())
        f.setFocusPolicy(Qt.NoFocus)
        f.verticalHeader().hide()
        f.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        f.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        f.setEditTriggers(QAbstractItemView.NoEditTriggers)
        f.setSelectionBehavior(view.selectionBehavior())
        f.setSelectionMode(view.selectionMode())
        f.setWordWrap(view.wordWrap())
        f.setAlternatingRowColors(view.alternatingRowColors())
        f.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        f.verticalHeader().setDefaultSectionSize(view.verticalHeader().defaultSectionSize())
        f.setStyleSheet("QTableView { border: none; border-right: 2px solid #C9D3DF; }")
        view.viewport().stackUnder(f)
        view.horizontalHeader().sectionResized.connect(self._section_resized)
        view.verticalHeader().sectionResized.connect(lambda i, _o, s: f.setRowHeight(i, s))
        f.verticalScrollBar().valueChanged.connect(view.verticalScrollBar().setValue)
        view.verticalScrollBar().valueChanged.connect(f.verticalScrollBar().setValue)
        m = view.model()
        for sig in (m.modelReset, m.columnsInserted, m.columnsRemoved, m.layoutChanged, m.rowsInserted):
            sig.connect(lambda *a: self.sync())
        view.installEventFilter(self)
        self.sync()

    def sync(self):
        try:
            self._sync()
        except RuntimeError:  # widget sudah dihapus (aplikasi ditutup)
            pass

    def _sync(self):
        f, v = self.frozen, self.view
        if f.model() is not v.model():
            f.setModel(v.model())
            f.setSelectionModel(v.selectionModel())
        for c in range(v.model().columnCount()):
            f.setColumnHidden(c, c >= self.n or v.isColumnHidden(c))
            if c < self.n:
                f.setColumnWidth(c, v.columnWidth(c))
        for r in range(v.model().rowCount()):
            hidden = v.isRowHidden(r)
            if f.isRowHidden(r) != hidden:
                f.setRowHidden(r, hidden)
        self._geometry()

    def _section_resized(self, idx, _old, size):
        if idx < self.n:
            self.frozen.setColumnWidth(idx, size)
            self._geometry()

    def _geometry(self):
        v, f = self.view, self.frozen
        w = sum(v.columnWidth(c) for c in range(min(self.n, v.model().columnCount())) if not v.isColumnHidden(c))
        f.horizontalHeader().setFixedHeight(v.horizontalHeader().height())
        f.setGeometry(v.verticalHeader().width() + v.frameWidth(), v.frameWidth(), w,
                      v.viewport().height() + v.horizontalHeader().height())
        f.verticalScrollBar().setValue(v.verticalScrollBar().value())

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            self._geometry()
        return False
