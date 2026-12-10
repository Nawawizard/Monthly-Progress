"""Jendela utama: sidebar navigasi, pemilihan proyek, impor/ekspor, backup/restore."""
from __future__ import annotations

import sqlite3
import traceback
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPushButton, QStackedWidget, QToolBar, QVBoxLayout, QWidget,
)

from .. import __version__, db, paths
from ..exporter import export_excel
from ..importer import import_workbook
from ..repository import Repository
from . import theme
from .input_page import InputPage
from .pages import CurvePage, DashboardPage, HistoryPage, MonitoringPage, ProjectPage
from .widgets import confirm, error, info, muted, page_title

KEEP_BACKUPS = 15


class WelcomePage(QWidget):
    def __init__(self, on_import, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 40, 40, 40)
        lay.addWidget(page_title("Selamat datang di Project Progress Monitor"))
        lay.addWidget(muted("Belum ada proyek di database. Mulai dengan mengimpor workbook monitoring "
                            "(format 'Prog <Bulan> <Tahun>', 'Progress Monitoring', 'Kurva S (Bulanan)'). "
                            "File sumber hanya dibaca dan tidak akan diubah."))
        b = QPushButton("Impor workbook Excel…")
        b.setObjectName("primary")
        b.setFixedWidth(240)
        b.clicked.connect(on_import)
        lay.addSpacing(12)
        lay.addWidget(b)
        lay.addStretch()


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
    def _build(self):
        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(230)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 16, 0, 12)
        t = QLabel("  Project Progress\n  Monitor")
        t.setStyleSheet("font-size: 14pt; font-weight: 600; padding-left: 10px;")
        sv.addWidget(t)
        sv.addSpacing(10)
        lbl = QLabel("   Proyek")
        lbl.setStyleSheet("color: #BFD0E4; font-size: 9pt;")
        sv.addWidget(lbl)
        self.project_cb = QComboBox()
        self.project_cb.setStyleSheet("margin: 0 10px;")
        sv.addWidget(self.project_cb)
        sv.addSpacing(10)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        for n in self.NAV:
            QListWidgetItem(n, self.nav)
        sv.addWidget(self.nav, 1)
        ver = QLabel(f"   v{__version__} • offline")
        ver.setStyleSheet("color: #9FB3CC; font-size: 8pt;")
        sv.addWidget(ver)
        h.addWidget(side)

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
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        tb = QToolBar("Aksi")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        acts = [("Impor Excel…", self.import_excel, "Ctrl+I"), ("Ekspor Excel…", self.export_excel, "Ctrl+E"),
                None, ("+ Tambah Periode", self.add_period, "Ctrl+Shift+N"), None,
                ("Backup Database", self.backup, "Ctrl+B"), ("Restore Database…", self.restore, None), None,
                ("Hapus Proyek", self.delete_project, None)]
        for a in acts:
            if a is None:
                tb.addSeparator()
                continue
            act = QAction(a[0], self)
            if a[2]:
                act.setShortcut(QKeySequence(a[2]))
            act.triggered.connect(a[1])
            tb.addAction(act)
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
    app.setStyleSheet(theme.QSS)
    try:
        w = MainWindow()
    except sqlite3.DatabaseError as e:
        QMessageBox.critical(None, "Database rusak", f"Database tidak dapat dibuka: {e}\n"
                                                     "Gunakan file backup di folder data/backups.")
        return 1
    w.show()
    return app.exec()
