@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
where py >nul 2>nul && (set PY=py) || (set PY=python)
echo Model ve 10 aciq ssenari yoxlanilir (1_BASLAT.bat islemelidir)...
(
 echo ===== MODEL =====
 %PY% app.py --check-llm
 echo.
 echo ===== AÇIQ SSENARİLƏR =====
 %PY% check_public.py --show
) > yoxlama_netice.txt 2>&1
start notepad yoxlama_netice.txt
echo Netice yoxlama_netice.txt faylindadir. Bu fayli Claude-a gonderin.
pause
