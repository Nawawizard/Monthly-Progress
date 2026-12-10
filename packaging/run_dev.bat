@echo off
REM Menjalankan aplikasi langsung dari source (tanpa build).
if not exist .venv ( python -m venv .venv && call .venv\Scripts\activate.bat && pip install -r requirements.txt ) else ( call .venv\Scripts\activate.bat )
python run_app.py
