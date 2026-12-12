@echo off
title GeoGlobeTales Studio - live tests
rem Run from the repository root (two levels above this script).
cd /d "%~dp0..\.."
echo Running the Studio test matrix (needs Internet). This takes a while...
".venv\Scripts\python.exe" -u tests\studio_live_matrix.py %* > logs\studio_test_log.txt 2>&1
set RC=%ERRORLEVEL%
type logs\studio_test_report.md
echo.
echo Full log: logs\studio_test_log.txt
pause
exit /b %RC%
