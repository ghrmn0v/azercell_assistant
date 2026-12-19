@echo off
chcp 65001 >nul
cd /d "%~dp0"
taskkill /F /FI "WINDOWTITLE eq Celery-high*" >nul 2>nul
taskkill /F /FI "WINDOWTITLE eq Celery-bg*" >nul 2>nul
taskkill /F /FI "WINDOWTITLE eq Celery-beat*" >nul 2>nul
timeout /t 2 /nobreak >nul
call 13_SERVISLER_BASLAT.bat
timeout /t 12 /nobreak >nul
py -c "import redis,os,time;from bot import envload;from celery_app import app;app.send_task('hp.analytics_rollup',queue='low');app.send_task('hp.analytics_rollup',queue='high');time.sleep(4);b=redis.Redis.from_url(os.environ['CELERY_BROKER_URL']);print('backlog',{q:b.llen(q) for q in ('high','normal','low')})" > isci_yoxla.txt 2>&1
call 4_SERVERI_YENILE.bat
