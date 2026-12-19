@echo off
chcp 65001 >nul
cd /d "%~dp0"
set CF=
where cloudflared >nul 2>nul && set CF=cloudflared
if not defined CF if exist "%ProgramFiles(x86)%\cloudflared\cloudflared.exe" set CF="%ProgramFiles(x86)%\cloudflared\cloudflared.exe"
if not defined CF if exist "%ProgramFiles%\cloudflared\cloudflared.exe" set CF="%ProgramFiles%\cloudflared\cloudflared.exe"
if not defined CF if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe" set CF="%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe"
if not defined CF (
  for /f "delims=" %%F in ('dir /b /s "%LOCALAPPDATA%\Microsoft\WinGet\Packages\cloudflared.exe" 2^>nul') do set CF="%%F"
)
if not defined CF (
  echo cloudflared tapilmadi, qurasdirilir...
  winget install --id Cloudflare.cloudflared -e --accept-source-agreements --accept-package-agreements
  echo Qurasdirma bitdi. Bu fayli yeniden isə salin.
  pause
  exit /b
)
echo cloudflared: %CF%
echo Asagida https://....trycloudflare.com unvani gorunecek.
echo Teshvil ucun: url=https://....trycloudflare.com/chat
echo Yoxlama bitene qeder bu pencereni ve komputeri BAGLAMAYIN.
%CF% tunnel --url http://localhost:8080
