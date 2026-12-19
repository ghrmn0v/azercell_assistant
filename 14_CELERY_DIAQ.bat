@echo off
chcp 65001 >nul
cd /d "%~dp0"
(
py -c "import celery,kombu,redis;print('celery',celery.__version__,'kombu',kombu.__version__,'redis',redis.__version__)"
py -c "import traceback,os;from bot import envload;from celery_app import app;print('broker',app.conf.broker_url.split('@')[-1]);r=app.send_task('hp.analytics_rollup',queue='low');print('send ok',r.id)" 
py -c "import traceback;from celery_app import app;print(app.control.ping(timeout=1))"
) > celery_diaq.txt 2>&1
