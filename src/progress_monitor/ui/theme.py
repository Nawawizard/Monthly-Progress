"""Warna & stylesheet (light mode)."""

PRIMARY = "#1F4E79"
ACCENT = "#2E75B6"
BG = "#F5F7FA"
CARD = "#FFFFFF"
BORDER = "#DDE3EA"
TEXT = "#1F2933"
MUTED = "#6B7785"

# Warna status konsisten di seluruh aplikasi
ACTUAL = "#1F77B4"     # biru: realisasi
FORECAST = "#ED7D31"   # oranye: proyeksi
PLANNED = "#7F7F7F"    # abu-abu: rencana
LEADING = "#2E7D32"
LAGGING = "#C62828"
THIS_PERIOD_BG = "#FFF6D5"   # sel yang diinput pada periode ini
FORECAST_BG = "#FDE9DA"
GROUP_BG = "#E8EEF6"
HEADER_BG = "#F1F4F8"
LOCKED_BG = "#EFEFEF"

QSS = f"""
QWidget {{ font-family: 'Segoe UI', 'Arial'; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QWidget#page {{ background: {BG}; }}
QFrame#sidebar {{ background: {PRIMARY}; }}
QFrame#sidebar QLabel {{ color: white; }}
QListWidget#nav {{ background: transparent; border: none; color: #DCE6F2; font-size: 10.5pt; outline: 0; }}
QListWidget#nav::item {{ padding: 10px 14px; border-radius: 6px; margin: 2px 8px; }}
QListWidget#nav::item:selected {{ background: rgba(255,255,255,0.18); color: white; }}
QListWidget#nav::item:hover {{ background: rgba(255,255,255,0.10); }}
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px; }}
QLabel#cardTitle {{ color: {MUTED}; font-size: 9pt; }}
QLabel#cardValue {{ font-size: 17pt; font-weight: 600; }}
QLabel#pageTitle {{ font-size: 15pt; font-weight: 600; color: {PRIMARY}; }}
QLabel#muted {{ color: {MUTED}; }}
QPushButton {{ background: white; border: 1px solid {BORDER}; border-radius: 5px; padding: 5px 12px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border: none; }}
QPushButton#primary:hover {{ background: {PRIMARY}; }}
QPushButton#danger {{ color: {LAGGING}; }}
QTableView, QTreeView, QTableWidget {{ background: white; border: 1px solid {BORDER}; gridline-color: #E6EAF0;
    selection-background-color: #CFE2F7; selection-color: {TEXT}; alternate-background-color: #FAFBFD; }}
QHeaderView::section {{ background: {HEADER_BG}; border: none; border-right: 1px solid {BORDER};
    border-bottom: 1px solid {BORDER}; padding: 4px; font-weight: 600; }}
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{ background: white;
    border: 1px solid {BORDER}; border-radius: 4px; padding: 3px 6px; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border-color: {ACCENT}; }}
QStatusBar {{ background: white; border-top: 1px solid {BORDER}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background: white; }}
QTabBar::tab {{ padding: 6px 14px; }}
QTabBar::tab:selected {{ background: white; border: 1px solid {BORDER}; border-bottom: none; }}
"""
