@echo off
chcp 65001 >nul
cd /d "%~dp0"
(
echo ---python---
where py & where python
py --version 2>&1 || python --version 2>&1
echo ---pip paketleri---
py -m pip --version 2>&1
py -m pip show redis celery psycopg psycopg2-binary 2>&1 | findstr /b "Name Version"
echo ---winget---
where winget
echo ---docker---
where docker & docker --version 2>&1 & docker info --format "{{.ServerVersion}}" 2>&1
echo ---wsl---
wsl --status 2>&1
wsl -l -v 2>&1
echo ---redis/memurai---
where redis-server 2>&1 & where memurai 2>&1
sc query Memurai 2>&1 | findstr STATE
sc query Redis 2>&1 | findstr STATE
echo ---postgres---
where psql 2>&1
dir /b "C:\Program Files\PostgreSQL" 2>&1
sc query state= all | findstr /i "postgresql" 2>&1
echo ---portlar---
netstat -ano | findstr /r ":6379 :5432"
) > muhit_netice.txt 2>&1
