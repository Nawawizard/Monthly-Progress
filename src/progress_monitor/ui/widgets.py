"""Widget bersama: kartu, KPI, grafik (Kurva S, batang, donat), helper dialog, kolom beku."""
from __future__ import annotations

import matplotlib

matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QMessageBox, QSizePolicy, QVBoxLayout, QWidget,
)

from ..engine import CurvePoint  # noqa: E402
from . import icons, theme  # noqa: E402

BULAN_SINGKAT = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


def short_label(key: int) -> str:
    return f"{BULAN_SINGKAT[key % 100 - 1]} '{str(key // 100)[2:]}"


def shadow(w: QWidget, blur: int = 28, alpha: int = 22, dy: int = 6) -> QWidget:
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    c = QColor(theme.NAVY)
    c.setAlpha(alpha)
    eff.setColor(c)
    w.setGraphicsEffect(eff)
    return w


class Panel(QFrame):
    """Kartu putih membulat dengan judul opsional. with_shadow=False untuk isi berat (tabel besar)."""

    def __init__(self, title: str | None = None, subtitle: str | None = None, with_shadow: bool = True,
                 margins: tuple[int, int, int, int] = (18, 16, 18, 16), parent=None):
        super().__init__(parent)
        self.setObjectName("panel")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(10)
        self.head = QHBoxLayout()
        self.head.setSpacing(8)
        if title:
            t = QLabel(title)
            t.setObjectName("cardTitle")
            self.head.addWidget(t)
        self.head.addStretch()
        if subtitle:
            st = QLabel(subtitle)
            st.setObjectName("muted")
            self.head.addWidget(st)
        if title or subtitle:
            self.body.addLayout(self.head)
        if with_shadow:
            shadow(self)


class IconTile(QLabel):
    def __init__(self, name: str, bg: str = theme.NAVY, fg: str = "white", size: int = 48, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignCenter)
        self.setPixmap(icons.pixmap(name, fg, int(size * 0.5)))
        self.setStyleSheet(f"background: {bg}; border-radius: {size // 3.4:.0f}px;")
        shadow(self, 16, 60, 4)


class Card(QFrame):
    """Kartu KPI: tile ikon | garis | nilai besar + label (gaya referensi)."""

    def __init__(self, title: str, icon_name: str = "percent", tile_bg: str = theme.NAVY, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumHeight(92)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(14)
        self.tile = IconTile(icon_name, tile_bg)
        lay.addWidget(self.tile)
        line = QFrame()
        line.setObjectName("vline")
        line.setFixedHeight(46)
        lay.addWidget(line)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = QLabel("-")
        self.value.setObjectName("kpiValue")
        self.title = QLabel(title)
        self.title.setObjectName("kpiLabel")
        self.sub = QLabel("")
        self.sub.setObjectName("kpiLabel")
        self.sub.setWordWrap(True)
        col.addStretch()
        col.addWidget(self.value)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        col.addStretch()
        lay.addLayout(col, 1)
        shadow(self)

    def set(self, value: str, sub: str = "", color: str | None = None) -> None:
        self.value.setText(value)
        self.value.setStyleSheet(f"color: {color};" if color else "")
        self.sub.setText(sub)
        self.sub.setVisible(bool(sub))


class Tile(QFrame):
    """Kotak statistik kecil (gaya 'Today's Status')."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.setObjectName("tile")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(2)
        self.value = QLabel("-")
        self.value.setObjectName("tileValue")
        self.value.setAlignment(Qt.AlignCenter)
        self.label = QLabel(label)
        self.label.setObjectName("tileLabel")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        lay.addWidget(self.value)
        lay.addWidget(self.label)

    def set(self, value: str, color: str | None = None):
        self.value.setText(value)
        self.value.setStyleSheet(f"color: {color};" if color else "")


class AccentBar(QFrame):
    """Baris sorotan dengan strip warna di kiri (gaya "Today's WOD")."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.setObjectName("tile")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 16, 0)
        lay.setSpacing(14)
        self.strip = QFrame()
        self.strip.setFixedWidth(10)
        self.strip.setMinimumHeight(54)
        self.strip.setStyleSheet(f"background: {theme.CORAL}; border-top-left-radius: 12px;"
                                 "border-bottom-left-radius: 12px;")
        lay.addWidget(self.strip)
        self.label = QLabel(label)
        self.label.setStyleSheet(f"font-weight: 600; color: {theme.NAVY}; font-size: 10pt;")
        lay.addWidget(self.label)
        lay.addStretch()
        col = QVBoxLayout()
        col.setSpacing(0)
        self.value = QLabel("-")
        self.value.setStyleSheet(f"font-weight: 700; color: {theme.NAVY}; font-size: 12pt;")
        self.value.setAlignment(Qt.AlignRight)
        self.sub = QLabel("")
        self.sub.setObjectName("muted")
        self.sub.setAlignment(Qt.AlignRight)
        col.addWidget(self.value)
        col.addWidget(self.sub)
        lay.addLayout(col)

    def set(self, value: str, sub: str, color: str):
        self.value.setText(value)
        self.value.setStyleSheet(f"font-weight: 700; color: {color}; font-size: 12pt;")
        self.sub.setText(sub)
        self.strip.setStyleSheet(f"background: {color}; border-top-left-radius: 12px;"
                                 "border-bottom-left-radius: 12px;")


# ------------------------------------------------------------------- grafik
def _style_axes(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(theme.BORDER)
    ax.tick_params(colors=theme.MUTED, labelsize=8, length=0)
    ax.grid(axis="y", color="#EDEFF5", lw=1)
    ax.set_axisbelow(True)


class _Canvas(QWidget):
    def __init__(self, parent=None, toolbar: bool = False, figsize=(6, 3.2)):
        super().__init__(parent)
        self.fig = Figure(figsize=figsize, dpi=100, facecolor="white")
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if toolbar:
            tb = NavigationToolbar2QT(self.canvas, self)
            tb.setStyleSheet("QToolBar { background: white; border: none; }")
            lay.addWidget(tb)
        lay.addWidget(self.canvas)


class CurveCanvas(_Canvas):
    """Grafik Kurva S (matplotlib) dengan toolbar zoom/pan."""

    def __init__(self, parent=None, toolbar: bool = True):
        super().__init__(parent, toolbar, (8, 4))

    def plot(self, points: list[CurvePoint], title: str | None = None) -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        _style_axes(ax)
        if not points:
            ax.text(0.5, 0.5, "Belum ada data", ha="center", va="center", transform=ax.transAxes,
                    color=theme.MUTED)
            self.canvas.draw_idle()
            return
        x = list(range(len(points)))
        labels = [short_label(p.period_key) for p in points]

        def series(attr):
            return [getattr(p, attr) if getattr(p, attr) is not None else float("nan") for p in points]

        plan, act, fc = series("plan_cum"), series("actual_cum"), series("forecast_cum")
        ax.bar([i - 0.17 for i in x], [p.plan or 0 for p in points], width=0.32, color=theme.SALMON, alpha=0.45,
               label="Rencana bulanan", zorder=2)
        ax.bar([i + 0.17 for i in x], [p.actual or 0 for p in points], width=0.32, color=theme.NAVY, alpha=0.85,
               label="Aktual bulanan", zorder=2)
        ax.plot(x, plan, color=theme.SALMON, lw=2.4, marker="o", ms=5, mfc="white", mew=2,
                label="Rencana kumulatif", zorder=3)
        ax.plot(x, act, color=theme.NAVY, lw=3, marker="o", ms=6, mfc="white", mew=2.2,
                label="Aktual kumulatif", zorder=4)
        if any(v == v for v in fc):
            ax.plot(x, fc, color=theme.CORAL, lw=2.4, ls=(0, (4, 3)), marker="o", ms=5, mfc="white", mew=2,
                    label="Proyeksi kumulatif", zorder=4)
        for i, p in enumerate(points):
            v, col = (p.actual_cum, theme.NAVY) if p.actual_cum is not None else (p.forecast_cum, theme.CORAL)
            if v is not None and v == v:
                ax.annotate(f"{v * 100:.2f}%", (i, v), textcoords="offset points", xytext=(0, 10), ha="center",
                            fontsize=8, color=col, fontweight="semibold")
        ax.set_xticks(x)
        many = len(points) > 9
        ax.set_xticklabels(labels, rotation=40 if many else 0, ha="right" if many else "center")
        ax.set_ylim(0, 1.08)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v * 100:.0f}%"))
        if title:
            ax.set_title(title, fontsize=10.5, color=theme.NAVY, loc="left", fontweight="semibold", pad=12)
        ax.legend(loc="upper left", fontsize=7.5, frameon=False, ncol=3, labelcolor=theme.TEXT,
                  handlelength=1.6, columnspacing=1.2)
        self.fig.tight_layout()
        self.canvas.draw_idle()


class BarCanvas(_Canvas):
    """Grafik batang per kelompok pekerjaan (gaya 'Batch Performance')."""

    def plot(self, labels: list[str], series: list[tuple[str, list[float], str]]) -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        _style_axes(ax)
        n = len(series)
        w = 0.72 / max(n, 1)
        x = list(range(len(labels)))
        for k, (name, vals, color) in enumerate(series):
            xs = [i - 0.36 + w * (k + 0.5) for i in x]
            ax.bar(xs, vals, width=w * 0.86, color=color, label=name, zorder=2)
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylim(0, 1.0)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v * 100:.0f}%"))
        ax.legend(loc="upper right", fontsize=7.5, frameon=False, labelcolor=theme.TEXT)
        self.fig.tight_layout()
        self.canvas.draw_idle()


class DonutCanvas(_Canvas):
    """Diagram donat (gaya 'Revenue Generated')."""

    def plot(self, values: list[float], colors: list[str], center: str, center_sub: str = "") -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.set_aspect("equal")
        vals = [max(v, 0) for v in values]
        if sum(vals) <= 0:
            vals, colors = [1], [theme.BORDER]
        ax.pie(vals, colors=colors, startangle=90, counterclock=False,
               wedgeprops={"width": 0.32, "edgecolor": "white", "linewidth": 3})
        ax.text(0, 0.08, center, ha="center", va="center", fontsize=15, fontweight="bold", color=theme.NAVY)
        if center_sub:
            ax.text(0, -0.2, center_sub, ha="center", va="center", fontsize=7.5, color=theme.MUTED)
        self.fig.subplots_adjust(0.02, 0.02, 0.98, 0.98)
        self.canvas.draw_idle()


def legend_row(color: str, label: str, value: str, sub: str = "") -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 2, 0, 2)
    lay.setSpacing(10)
    sw = QLabel()
    sw.setFixedSize(14, 14)
    sw.setStyleSheet(f"background: {color}; border-radius: 4px;")
    lay.addWidget(sw, 0, Qt.AlignTop)
    col = QVBoxLayout()
    col.setSpacing(0)
    t = QLabel(f"<span style='font-weight:600;color:{theme.NAVY}'>{label}</span>")
    col.addWidget(t)
    st = QLabel(f"<b style='color:{theme.TEXT}'>{value}</b> <span style='color:{theme.MUTED}'>{sub}</span>")
    col.addWidget(st)
    lay.addLayout(col, 1)
    return w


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
