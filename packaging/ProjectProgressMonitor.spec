# PyInstaller spec — build: pyinstaller packaging/ProjectProgressMonitor.spec --noconfirm
# Hasil: dist/ProjectProgressMonitor/ProjectProgressMonitor.exe (mode folder, start lebih cepat).
from pathlib import Path

root = Path(SPECPATH).parent

a = Analysis(
    [str(root / "run_app.py")],
    pathex=[str(root / "src")],
    datas=[(str(root / "src/progress_monitor/ui/fonts"), "progress_monitor/ui/fonts")],
    hiddenimports=["matplotlib.backends.backend_qtagg", "openpyxl.cell._writer", "PySide6.QtSvg"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ProjectProgressMonitor",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ProjectProgressMonitor", upx=False)
