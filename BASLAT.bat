@echo off
chcp 65001 >nul
cd /d "%~dp0"
title HackProp T16 - AbsoluteDevs
set PY=
where py >nul 2>nul && set PY=py
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
  echo Python tapilmadi. https://www.python.org/downloads/ unvanindan yukleyin
  echo ve qurasdirarken "Add python.exe to PATH" isaretleyin.
  pause & exit /b 1
)
echo.
echo   HackProp T16 - AbsoluteDevs
echo   ---------------------------
echo   1) Yerli demo  (yalniz bu komputerde: http://127.0.0.1:8080/)
echo   2) Internete cixar  (tehvil ucun HTTPS unvan, T16.txt avtomatik yenilenir)
echo   3) Yoxlama  (serveri qaldirib 18 ictimai testi isledir)
echo.
set /p M="Secin [1/2/3] (Enter = 1): "
if "%M%"=="2" (%PY% run.py --tunnel) else if "%M%"=="3" (%PY% run.py --check --no-browser) else (%PY% run.py)
pause
