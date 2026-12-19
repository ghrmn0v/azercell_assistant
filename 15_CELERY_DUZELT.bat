@echo off
chcp 65001 >nul
cd /d "%~dp0"
(
py -m pip install --disable-pip-version-check packaging
taskkill /F /FI "WINDOWTITLE eq Celery-high*"
taskkill /F /FI "WINDOWTITLE eq Celery-bg*"
taskkill /F /FI "WINDOWTITLE eq Celery-beat*"
timeout /t 2 /nobreak
call 13_SERVISLER_BASLAT.bat
timeout /t 12 /nobreak
py -c "from celery_app import app;r=app.send_task('hp.analytics_rollup',queue='low');print('send ok');import redis,os;from bot import envload;b=redis.Redis.from_url(os.environ["CELERY_BROKER_URL"]);import time;time.sleep(3);print("backlog",{q:b.llen(q) for q in ("high","normal","low")})"
call 4_SERVERI_YENILE.bat
) > celery_duzelt.txt 2>&1
