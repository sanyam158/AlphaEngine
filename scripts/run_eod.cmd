@echo off
REM Daily AlphaEngine end-of-day job (used by Windows Task Scheduler).
REM Runs from the repo folder so .env, alphaengine.db and var\data resolve correctly.
cd /d "%~dp0.."
REM Log output contains Rupee symbols; force UTF-8 (redirected console defaults to cp1252).
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
call .venv\Scripts\alphaengine.exe scheduler run-eod >> var\eod.log 2>&1
