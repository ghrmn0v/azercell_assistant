@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
where py >nul 2>nul && (set PY=py) || (set PY=python)
echo Kohne serverler ve tunel baglanir...
taskkill /F /IM python.exe >nul 2>nul
taskkill /F /IM py.exe >nul 2>nul
taskkill /F /IM cloudflared.exe >nul 2>nul
timeout /t 2 /nobreak >nul
del /q tunnel.log tunnel_url.txt 2>nul
echo Hesab xidmeti (8765) basladilir...
start "Hesab xidmeti 8765" /min cmd /k %PY% service.py
timeout /t 2 /nobreak >nul
echo Komekci server (8080) basladilir...
start "Komekci server 8080" /min cmd /k "%PY% app.py --port 8080 > server.log 2>&1"
timeout /t 3 /nobreak >nul
set CF=
where cloudflared >nul 2>nul && set CF=cloudflared
if not defined CF if exist "%ProgramFiles(x86)%\cloudflared\cloudflared.exe" set CF="%ProgramFiles(x86)%\cloudflared\cloudflared.exe"
if not defined CF if exist "%ProgramFiles%\cloudflared\cloudflared.exe" set CF="%ProgramFiles%\cloudflared\cloudflared.exe"
if not defined CF if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe" set CF="%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe"
if not defined CF for /f "delims=" %%F in ('dir /b /s "%LOCALAPPDATA%\Microsoft\WinGet\Packages\cloudflared.exe" 2^>nul') do set CF="%%F"
if not defined CF (echo cloudflared tapilmadi> tunnel_url.txt & goto end)
echo Tunel basladilir...
start "Tunel" /min cmd /k "%CF% tunnel --url http://localhost:8080 --logfile tunnel.log"
set /a N=0
:wait
timeout /t 2 /nobreak >nul
powershell -NoProfile -Command "$m=Select-String -Path tunnel.log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1; if($m){$m.Matches[0].Value | Out-File -Encoding ascii tunnel_url.txt}"
if exist tunnel_url.txt goto end
set /a N+=1
if %N% lss 30 goto wait
echo tunel unvani alinmadi> tunnel_url.txt
:end
echo.
type tunnel_url.txt
echo.
echo Hazirdir. Bu pencereni baglaya bilersiniz. Kicildilmis 3 pencereni (Hesab xidmeti, Komekci server, Tunel) BAGLAMAYIN.
timeout /t 15
