@echo off
REM Build Project Progress Monitor untuk Windows (jalankan dari folder repo).
REM Prasyarat: Python 3.11+ 64-bit terpasang dan ada di PATH.
setlocal
python -m venv .venv || goto :error
call .venv\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip || goto :error
pip install -r requirements-dev.txt || goto :error
python -m pytest -q -p no:warnings || goto :error
pyinstaller packaging\ProjectProgressMonitor.spec --noconfirm --clean || goto :error
echo.
echo Selesai: dist\ProjectProgressMonitor\ProjectProgressMonitor.exe
echo Salin seluruh folder dist\ProjectProgressMonitor ke komputer pengguna.
goto :eof
:error
echo Build gagal (kode %errorlevel%).
exit /b %errorlevel%
