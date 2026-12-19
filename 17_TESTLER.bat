@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
(
echo === UNIT ===
py tests_platform.py
echo === INFRA ===
set TEST_INFRA=1
py tests_platform.py Infra
set TEST_INFRA=
echo === TESTLER BITDI ===
) > testler.txt 2>&1
