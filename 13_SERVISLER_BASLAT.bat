@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Redis, PostgreSQL və Celery işçilərini başladır (artıq işləyirsə, toxunmur). Kompüter yenidən açılandan sonra da bunu işə salın.
netstat -ano | findstr /r "127.0.0.1:6379.*LISTENING" >nul || start "Redis 6379" /min tools\redis\redis-server.exe --port 6379 --bind 127.0.0.1
netstat -ano | findstr /r "127.0.0.1:5432.*LISTENING" >nul || tools\pg\package\native\bin\pg_ctl.exe -D tools\pgdata -l tools\pg.log -o "-p 5432 -h 127.0.0.1" start
timeout /t 3 /nobreak >nul
where py >nul 2>nul && (set PY=py) || (set PY=python)
tasklist /v /fi "imagename eq cmd.exe" | findstr /i "Celery-high" >nul || start "Celery-high" /min cmd /k %PY% -m celery -A celery_app worker -Q high -n high@%%h --pool=solo --without-mingle --without-gossip -l info
tasklist /v /fi "imagename eq cmd.exe" | findstr /i "Celery-bg" >nul || start "Celery-bg" /min cmd /k %PY% -m celery -A celery_app worker -Q normal,low -n bg@%%h --pool=solo --without-mingle --without-gossip -l info
tasklist /v /fi "imagename eq cmd.exe" | findstr /i "Celery-beat" >nul || start "Celery-beat" /min cmd /k %PY% -m celery -A celery_app beat -l info -s tools\celerybeat-schedule
echo Servisler basladildi.
