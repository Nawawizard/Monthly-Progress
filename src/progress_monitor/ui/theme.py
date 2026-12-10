"""Tema visual: navy + coral + salmon di atas latar abu-abu muda, kartu putih membulat, font Poppins."""

FONT = "Poppins"

NAVY = "#1D2B6B"
NAVY_DARK = "#152056"
NAVY_TINT = "#E8EBF7"
CORAL = "#EF5B5B"
CORAL_TINT = "#FDE8E7"
SALMON = "#F7A29C"
SALMON_TINT = "#FEF1EF"

PRIMARY = NAVY
ACCENT = CORAL
BG = "#EEF0F6"
CARD = "#FFFFFF"
SURFACE = "#F6F7FB"
BORDER = "#E6E9F2"
TEXT = "#2A2F45"
HEADING = NAVY
MUTED = "#9AA0B8"

# Warna semantik konsisten di seluruh aplikasi
ACTUAL = NAVY       # realisasi
FORECAST = CORAL    # proyeksi
PLANNED = SALMON    # rencana kontrak
LEADING = "#1FA971"
LAGGING = CORAL
THIS_PERIOD_BG = NAVY_TINT   # sel yang diinput pada periode ini
FORECAST_BG = CORAL_TINT
GROUP_BG = "#EEF1F9"
HEADER_BG = "#F7F8FC"
LOCKED_BG = "#EFEFEF"
ZERO_BG = "#F4F5F8"

SERIES = (CORAL, NAVY, SALMON)  # urutan warna seperti referensi

QSS = f"""
* {{ font-family: '{FONT}', 'Segoe UI', 'Arial'; }}
QWidget {{ font-size: 9pt; color: {TEXT}; }}
QMainWindow, QWidget#root, QWidget#page, QScrollArea#pageScroll, QWidget#scrollBody {{ background: {BG}; }}
QToolTip {{ background: {NAVY}; color: white; border: none; padding: 6px 8px; border-radius: 6px; }}

/* ---------- sidebar ---------- */
QFrame#sidebar {{ background: {NAVY}; border-radius: 22px; }}
QFrame#sidebar QLabel {{ color: white; background: transparent; }}
QLabel#brand {{ font-size: 13pt; font-weight: 700; letter-spacing: 0.5px; }}
QLabel#sideCaption {{ color: #AEB8DC; font-size: 8pt; }}
QListWidget#nav {{ background: transparent; border: none; color: #E4E8F7; outline: 0; font-weight: 500; }}
QListWidget#nav::item {{ padding: 11px 12px; margin: 3px 0 3px 14px;
    border-top-left-radius: 20px; border-bottom-left-radius: 20px; }}
QListWidget#nav::item:hover {{ background: rgba(255,255,255,0.08); }}
QListWidget#nav::item:selected {{ background: {BG}; color: {NAVY}; font-weight: 600; }}
QFrame#sideCard {{ background: white; border-radius: 16px; }}
QFrame#sideCard QLabel {{ color: {NAVY}; }}
QFrame#sideCard QLabel#sideCardMuted {{ color: {MUTED}; font-size: 8pt; }}

/* ---------- kartu & teks ---------- */
QFrame#card, QFrame#topbar, QFrame#panel {{ background: {CARD}; border-radius: 16px; border: none; }}
QFrame#tile {{ background: {SURFACE}; border-radius: 12px; }}
QLabel {{ background: transparent; }}
QLabel#welcome {{ font-size: 12pt; font-weight: 600; color: {HEADING}; }}
QLabel#pageTitle {{ font-size: 14pt; font-weight: 600; color: {HEADING}; }}
QLabel#cardTitle {{ font-size: 10.5pt; font-weight: 600; color: {HEADING}; }}
QLabel#kpiValue {{ font-size: 18pt; font-weight: 700; color: {HEADING}; }}
QLabel#kpiLabel {{ color: {MUTED}; font-size: 8.5pt; }}
QLabel#tileValue {{ font-size: 13pt; font-weight: 700; color: {HEADING}; }}
QLabel#tileLabel {{ color: {TEXT}; font-size: 8pt; font-weight: 500; }}
QLabel#muted {{ color: {MUTED}; }}
QFrame#vline {{ background: {BORDER}; max-width: 1px; min-width: 1px; }}

/* ---------- tombol ---------- */
QPushButton {{ background: white; border: 1px solid {BORDER}; border-radius: 15px; padding: 6px 16px;
    font-weight: 500; color: {NAVY}; }}
QPushButton:hover {{ border-color: {NAVY}; }}
QPushButton:pressed {{ background: {NAVY_TINT}; }}
QPushButton#primary {{ background: {NAVY}; color: white; border: 1px solid {NAVY}; border-radius: 15px; }}
QPushButton#primary:hover {{ background: {NAVY_DARK}; }}
QPushButton#accent {{ background: {CORAL}; color: white; border: 1px solid {CORAL}; border-radius: 15px; }}
QPushButton#accent:hover {{ background: #E04848; }}
QPushButton#danger {{ color: {CORAL}; }}
QPushButton#iconButton {{ border-radius: 15px; padding: 6px; min-width: 18px; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}
QMenu {{ background: white; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; color: {TEXT}; }}
QMenu::item:selected {{ background: {NAVY_TINT}; color: {NAVY}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 6px; }}

/* ---------- input ---------- */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{ background: {SURFACE};
    border: 1px solid {BORDER}; border-radius: 10px; padding: 5px 10px; min-height: 18px; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border-color: {NAVY}; background: white; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: white; border: 1px solid {BORDER}; selection-background-color: {NAVY_TINT};
    selection-color: {NAVY}; outline: 0; padding: 4px; }}
QCheckBox {{ color: {TEXT}; spacing: 6px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid #C9CEDF; background: white; }}
QCheckBox::indicator:checked {{ background: {NAVY}; border-color: {NAVY}; }}
QCalendarWidget QWidget {{ alternate-background-color: {SURFACE}; }}
QCalendarWidget QToolButton {{ color: {NAVY}; font-weight: 600; background: transparent; }}
QCalendarWidget QAbstractItemView:enabled {{ selection-background-color: {NAVY}; selection-color: white; }}

/* ---------- tabel ---------- */
QTableView, QTableWidget {{ background: white; border: none; gridline-color: #EEF0F6;
    selection-background-color: {NAVY_TINT}; selection-color: {NAVY}; alternate-background-color: #FAFBFE; }}
QTableView::item {{ padding: 0 4px; }}
QHeaderView {{ background: white; }}
QHeaderView::section {{ background: white; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px 4px; font-weight: 600; font-size: 8.5pt; }}
QTableCornerButton::section {{ background: white; border: none; }}

/* ---------- tab, scrollbar, statusbar ---------- */
QTabWidget::pane {{ border: none; background: white; border-radius: 12px; top: -1px; }}
QTabBar::tab {{ padding: 8px 18px; color: {MUTED}; font-weight: 500; background: transparent; border: none; }}
QTabBar::tab:selected {{ color: {NAVY}; border-bottom: 2px solid {CORAL}; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #CDD2E3; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #CDD2E3; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QStatusBar {{ background: {BG}; color: {MUTED}; font-size: 8pt; }}
QSplitter::handle {{ background: transparent; }}
QDialog {{ background: {BG}; }}
QMessageBox {{ background: white; }}
"""
