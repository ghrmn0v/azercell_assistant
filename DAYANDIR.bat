@echo off
chcp 65001 >nul
echo Server, hesab xidmeti ve tunel dayandirilir...
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R "127.0.0.1:8080 127.0.0.1:8765" ^| findstr LISTENING') do taskkill /F /PID %%p >nul 2>nul
taskkill /F /IM cloudflared.exe >nul 2>nul
echo Hazirdir.
timeout /t 3
