"""Jendela utama: sidebar navigasi, pemilihan proyek, impor/ekspor, backup/restore."""
from __future__ import annotations

import sqlite3
import traceback
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QAction, QFont, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMenu, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import __version__, db, paths
from ..exporter import export_excel
from ..importer import import_workbook
from ..repository import Repository
from . import icons, theme
from .fonts import load_fonts
from .input_page import InputPage
from .pages import CurvePage, DashboardPage, HistoryPage, MonitoringPage, ProjectPage
from .widgets import Panel, confirm, error, info, muted, page_title, shadow

KEEP_BACKUPS = 15


class WelcomePage(QWidget):
    def __init__(self, on_import, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 10, 6)
        panel = Panel()
        outer.addWidget(panel)
        outer.addStretch()
        lay = panel.body
        lay.setContentsMargins(36, 30, 36, 30)
        lay.addWidget(page_title("Mulai monitoring proyek"))
        lay.addWidget(muted("Belum ada proyek di database. Mulai dengan mengimpor workbook monitoring "
                            "(format 'Prog <Bulan> <Tahun>', 'Progress Monitoring', 'Kurva S (Bulanan)'). "
                            "File sumber hanya dibaca dan tidak akan diubah."))
        b = QPushButton("Impor workbook Excel…")
        b.setObjectName("primary")
        b.setFixedWidth(240)
        b.clicked.connect(on_import)
        lay.addSpacing(12)
        lay.addWidget(b)


class MainWindow(QMainWindow):
    NAV = ["Dashboard", "Input Progres", "Progress Monitoring", "Kurva S", "Proyek & Periode", "Riwayat"]

    def __init__(self, db_file: Path | None = None):
        super().__init__()
        self.db_file = Path(db_file or paths.db_path())
        self.conn = db.connect(self.db_file)
        self.repo = Repository(self.conn)
        self.pid: int | None = None
        self.settings = QSettings("ProjectProgressMonitor", "PPM")
        self.setWindowTitle("Project Progress Monitor")
        self.resize(1440, 880)
        self._build()
        self._load_projects()

    # ------------------------------------------------------------------ UI
    NAV_ICONS = ["dashboard", "input", "table", "curve", "project", "history"]
    SUBTITLES = {
        "Dashboard": "Ringkasan progres proyek",
        "Input Progres": "Isi tanggal tahap & Prorate — tersimpan otomatis",
        "Progress Monitoring": "Rekap kumulatif per periode",
        "Kurva S": "Rencana, realisasi, dan proyeksi",
        "Proyek & Periode": "Informasi proyek, periode monitoring, bobot",
        "Riwayat": "Audit log & log impor",
    }

    def _build(self):
        central = QWidget()
        central.setObjectName("root")
        h = QHBoxLayout(central)
        h.setContentsMargins(16, 16, 16, 8)
        h.setSpacing(18)

        # --- sidebar
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 22, 0, 16)
        sv.setSpacing(6)
        brand = QHBoxLayout()
        brand.setContentsMargins(22, 0, 16, 0)
        logo = QLabel()
        logo.setPixmap(icons.pixmap("logo", "white", 26, 2.2))
        brand.addWidget(logo)
        bt = QLabel("PROGRESS\nMONITOR")
        bt.setObjectName("brand")
        bt.setStyleSheet("font-size: 11pt; font-weight: 700; line-height: 90%;")
        brand.addWidget(bt)
        brand.addStretch()
        sv.addLayout(brand)
        sv.addSpacing(18)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setFocusPolicy(Qt.NoFocus)
        for n, ic in zip(self.NAV, self.NAV_ICONS):
            QListWidgetItem(icons.icon(ic, "#DCE2F5", theme.NAVY, 18), "  " + n, self.nav)
        sv.addWidget(self.nav, 1)
        card = QFrame()
        card.setObjectName("sideCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 14, 14, 14)
        cl.setSpacing(6)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("report", theme.CORAL, 34, 2))
        ic.setAlignment(Qt.AlignCenter)
        cl.addWidget(ic)
        t1 = QLabel("Laporan bulanan")
        t1.setAlignment(Qt.AlignCenter)
        t1.setStyleSheet("font-weight: 600;")
        cl.addWidget(t1)
        t2 = QLabel("Ekspor ke Excel lengkap\ndengan grafik Kurva S")
        t2.setObjectName("sideCardMuted")
        t2.setAlignment(Qt.AlignCenter)
        cl.addWidget(t2)
        eb = QPushButton("Ekspor Excel")
        eb.setObjectName("accent")
        eb.clicked.connect(self.export_excel)
        cl.addWidget(eb)
        wrap = QHBoxLayout()
        wrap.setContentsMargins(16, 0, 16, 0)
        wrap.addWidget(card)
        sv.addLayout(wrap)
        ver = QLabel(f"v{__version__} • offline")
        ver.setObjectName("sideCaption")
        ver.setAlignment(Qt.AlignCenter)
        sv.addWidget(ver)
        h.addWidget(side)

        # --- konten: topbar + halaman
        right = QVBoxLayout()
        right.setSpacing(16)
        top = QFrame()
        top.setObjectName("topbar")
        shadow(top, 24, 14, 4)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(22, 12, 14, 12)
        tl.setSpacing(10)
        tcol = QVBoxLayout()
        tcol.setSpacing(0)
        self.title_lbl = QLabel("Selamat datang")
        self.title_lbl.setMinimumWidth(10)
        self.title_lbl.setObjectName("welcome")
        self.sub_lbl = QLabel("")
        self.sub_lbl.setObjectName("muted")
        self.sub_lbl.setMinimumWidth(10)
        tcol.addWidget(self.title_lbl)
        tcol.addWidget(self.sub_lbl)
        tl.addLayout(tcol)
        tl.addStretch()
        self.project_cb = QComboBox()
        self.project_cb.setMinimumWidth(220)
        self.project_cb.setMaximumWidth(380)
        self.project_cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.project_cb.setMinimumContentsLength(20)
        self.project_cb.setToolTip("Pilih proyek")
        tl.addWidget(self.project_cb)
        add = QPushButton(" Tambah Periode")
        add.setObjectName("primary")
        add.setIcon(icons.icon("plus", "white"))
        add.clicked.connect(self.add_period)
        tl.addWidget(add)
        more = QPushButton()
        more.setObjectName("iconButton")
        more.setIcon(icons.icon("more", theme.NAVY))
        more.setToolTip("Menu")
        menu = QMenu(more)
        acts = [("Impor Excel…", self.import_excel, "Ctrl+I", "upload"),
                ("Ekspor Excel…", self.export_excel, "Ctrl+E", "download"), None,
                ("Tambah Periode", self.add_period, "Ctrl+Shift+N", "plus"), None,
                ("Backup Database…", self.backup, "Ctrl+B", "layers"),
                ("Restore Database…", self.restore, None, "history"), None,
                ("Hapus Proyek…", self.delete_project, None, None)]
        for a in acts:
            if a is None:
                menu.addSeparator()
                continue
            act = QAction(a[0], self)
            if a[3]:
                act.setIcon(icons.icon(a[3], theme.NAVY))
            if a[2]:
                act.setShortcut(QKeySequence(a[2]))
            act.triggered.connect(a[1])
            menu.addAction(act)
            self.addAction(act)  # shortcut aktif di seluruh jendela
        more.setMenu(menu)
        tl.addWidget(more)
        right.addWidget(top)

        self.stack = QStackedWidget()
        self.dashboard = DashboardPage(self.repo)
        self.input = InputPage(self.repo)
        self.monitoring = MonitoringPage(self.repo)
        self.curve = CurvePage(self.repo)
        self.project = ProjectPage(self.repo)
        self.history = HistoryPage(self.repo)
        self.pages = [self.dashboard, self.input, self.monitoring, self.curve, self.project, self.history]
        for p in self.pages:
            self.stack.addWidget(p)
        self.welcome = WelcomePage(self.import_excel)
        self.stack.addWidget(self.welcome)
        right.addWidget(self.stack, 1)
        h.addLayout(right, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage(f"Database: {self.db_file}")

        self.nav.currentRowChanged.connect(self._nav)
        self.project_cb.currentIndexChanged.connect(self._project_changed)
        self.input.data_changed.connect(self._mark_dirty)
        self.project.changed.connect(self._project_data_changed)
        self._dirty = set()

    # -------------------------------------------------------------- projects
    def _load_projects(self, select: int | None = None):
        projs = self.repo.projects()
        self.project_cb.blockSignals(True)
        self.project_cb.clear()
        for p in projs:
            self.project_cb.addItem(p["project_name"][:60], p["id"])
        self.project_cb.blockSignals(False)
        if not projs:
            self.pid = None
            self.nav.setEnabled(False)
            self.stack.setCurrentWidget(self.welcome)
            return
        self.nav.setEnabled(True)
        ids = [p["id"] for p in projs]
        last = select or self.settings.value("last_project", None, int)
        self.project_cb.setCurrentIndex(ids.index(last) if last in ids else 0)
        self._project_changed()

    def _project_changed(self, *_):
        self.pid = self.project_cb.currentData()
        if self.pid is None:
            return
        self.settings.setValue("last_project", self.pid)
        self._dirty = set(range(len(self.pages)))
        if self.nav.currentRow() < 0:
            self.nav.setCurrentRow(0)
        else:
            self._nav(self.nav.currentRow())

    def _nav(self, row: int):
        if self.pid is None or row < 0:
            return
        name = self.NAV[row]
        if row == 0:
            self.title_lbl.setText("Selamat datang di Project Progress Monitor")
        else:
            self.title_lbl.setText(name)
        proj = self.project_cb.currentText()
        self.sub_lbl.setText(f"{self.SUBTITLES.get(name, '')} • {proj}" if proj else self.SUBTITLES.get(name, ""))
        page = self.pages[row]
        self.stack.setCurrentWidget(page)
        if row in self._dirty:
            QGuiApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                page.load(self.pid)
            finally:
                QGuiApplication.restoreOverrideCursor()
            self._dirty.discard(row)

    def _mark_dirty(self):
        cur = self.nav.currentRow()
        self._dirty = {i for i in range(len(self.pages)) if i != cur}

    def _project_data_changed(self):
        self._load_projects(select=self.pid)
        self._dirty = set(range(len(self.pages)))
        self._nav(self.nav.currentRow())

    # --------------------------------------------------------------- actions
    def import_excel(self):
        start = self.settings.value("last_dir", str(paths.app_dir()))
        f, _ = QFileDialog.getOpenFileName(self, "Impor workbook monitoring", start, "Excel (*.xlsx *.xlsm)")
        if not f:
            return
        self.settings.setValue("last_dir", str(Path(f).parent))
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage("Mengimpor workbook… (file sumber hanya dibaca)")
        QApplication.processEvents()
        try:
            db.backup(self.conn, backup_dir=paths.backup_dir())
            res = import_workbook(self.repo, f, today=date.today())
        except Exception as e:  # noqa: BLE001
            QGuiApplication.restoreOverrideCursor()
            error(self, "Impor gagal", f"{e}\n\n{traceback.format_exc(limit=3)}")
            return
        QGuiApplication.restoreOverrideCursor()
        warn, err = res.count("WARN"), res.count("ERROR")
        info(self, "Impor selesai",
             f"Proyek berhasil diimpor.\n{len(res.item_rows)} item, {len(res.period_ids)} periode.\n"
             f"{warn} peringatan, {err} kesalahan — lihat menu Riwayat › Log impor.\n\n"
             "Periode yang dimulai setelah hari ini diberi status Forecast (Proyeksi); "
             "ubah di menu Proyek & Periode bila perlu.")
        self._load_projects(select=res.project_id)

    def export_excel(self):
        if self.pid is None:
            return
        p = self.repo.project(self.pid)
        name = f"Laporan Monitoring - {p['project_name'][:60]} - {datetime.now():%Y%m%d}.xlsx"
        name = "".join(ch for ch in name if ch not in '\\/:*?"<>|')
        start = Path(self.settings.value("last_dir", str(paths.app_dir()))) / name
        f, _ = QFileDialog.getSaveFileName(self, "Ekspor ke Excel", str(start), "Excel (*.xlsx)")
        if not f:
            return
        src = p["source_file"]
        if src and Path(f).name == src and not confirm(
                self, "Ekspor", "Nama file sama dengan file sumber impor. Lanjutkan menyimpan sebagai file ini?"):
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = export_excel(self.repo, self.pid, f)
        except Exception as e:  # noqa: BLE001
            QGuiApplication.restoreOverrideCursor()
            error(self, "Ekspor gagal", str(e))
            return
        QGuiApplication.restoreOverrideCursor()
        self.settings.setValue("last_dir", str(Path(out).parent))
        info(self, "Ekspor selesai", f"Laporan tersimpan:\n{out}")

    def add_period(self):
        if self.pid is None:
            return
        self.nav.setCurrentRow(self.NAV.index("Proyek & Periode"))
        self.project._add_period()

    def backup(self, silent: bool = False):
        if not silent:
            f, _ = QFileDialog.getSaveFileName(
                self, "Simpan backup database",
                str(paths.backup_dir() / f"monitoring_{datetime.now():%Y%m%d_%H%M%S}.db"), "SQLite (*.db)")
            if not f:
                return
            out = db.backup(self.conn, f)
            info(self, "Backup", f"Backup tersimpan:\n{out}")
        else:
            db.backup(self.conn, backup_dir=paths.backup_dir())
            olds = sorted(paths.backup_dir().glob("monitoring_*.db"))
            for old in olds[:-KEEP_BACKUPS]:
                old.unlink(missing_ok=True)

    def restore(self):
        f, _ = QFileDialog.getOpenFileName(self, "Pilih file backup", str(paths.backup_dir()), "SQLite (*.db)")
        if not f:
            return
        if not confirm(self, "Restore", "Database saat ini akan diganti dengan backup yang dipilih "
                                        "(database lama disimpan sebagai *.before-restore). Lanjutkan?"):
            return
        self.conn.close()
        try:
            db.restore(self.db_file, f)
        except Exception as e:  # noqa: BLE001
            error(self, "Restore gagal", str(e))
        self.conn = db.connect(self.db_file)
        self.repo.conn = self.conn
        self._load_projects()
        info(self, "Restore", "Database berhasil dipulihkan.")

    def delete_project(self):
        if self.pid is None:
            return
        p = self.repo.project(self.pid)
        if not confirm(self, "Hapus proyek", f"Hapus proyek '{p['project_name']}' beserta seluruh datanya?\n"
                                             "Backup otomatis dibuat sebelum penghapusan."):
            return
        self.backup(silent=True)
        self.repo.delete_project(self.pid)
        self._load_projects()

    def closeEvent(self, e):
        try:
            if self.repo.projects():
                self.backup(silent=True)
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.conn.close()
        except sqlite3.Error:
            pass
        super().closeEvent(e)


def run(argv=None) -> int:
    import sys
    app = QApplication(argv or sys.argv)
    app.setApplicationName("Project Progress Monitor")
    app.setStyle("Fusion")
    family = load_fonts()
    app.setFont(QFont(family, 9))
    app.setStyleSheet(theme.QSS.replace(f"'{theme.FONT}'", f"'{family}'"))
    try:
        w = MainWindow()
    except sqlite3.DatabaseError as e:
        QMessageBox.critical(None, "Database rusak", f"Database tidak dapat dibuka: {e}\n"
                                                     "Gunakan file backup di folder data/backups.")
        return 1
    w.show()
    return app.exec()
