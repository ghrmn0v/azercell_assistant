@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
where py >nul 2>nul && (set PY=py) || (set PY=python)
echo Serverler yenilenir (tunele toxunulmur, unvan deyismir)...
taskkill /F /IM python.exe >nul 2>nul
taskkill /F /IM py.exe >nul 2>nul
timeout /t 2 /nobreak >nul
start "Hesab xidmeti 8765" /min cmd /k %PY% service.py
timeout /t 2 /nobreak >nul
start "Komekci server 8080" /min cmd /k "%PY% app.py --port 8080 > server.log 2>&1"
timeout /t 3 /nobreak >nul
echo Hazirdir.
timeout /t 5
