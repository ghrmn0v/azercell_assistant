@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
where py >nul 2>nul && (set PY=py) || (set PY=python)
echo Hesab xidmeti ve kömekci basladilir...
start "Hesab xidmeti (8765)" cmd /k %PY% service.py
timeout /t 2 /nobreak >nul
start "Komekci server (8080)" cmd /k %PY% app.py --port 8080
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:8080/
echo Hazirdir. Brauzerde http://127.0.0.1:8080/ acildi. Pencereleri baglamayin.
pause
