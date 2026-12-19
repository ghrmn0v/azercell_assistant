@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
where py >nul 2>nul && (set PY=py) || (set PY=python)
echo Serverler yenilenir (tunele ve Celery iscilerine toxunulmur, unvan deyismir)...
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R "127.0.0.1:8080 127.0.0.1:8765 0.0.0.0:8080" ^| findstr LISTENING') do taskkill /F /PID %%p >nul 2>nul
timeout /t 2 /nobreak >nul
start "Hesab xidmeti 8765" /min cmd /k %PY% service.py
timeout /t 2 /nobreak >nul
start "Komekci server 8080" /min cmd /k "%PY% app.py --port 8080 > server.log 2>&1"
timeout /t 3 /nobreak >nul
echo Hazirdir.
timeout /t 5
