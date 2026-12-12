@echo off
title GeoGlobeTales - test render
rem Run from the repository root (two levels above this script).
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
  echo [FAILED] The app is not installed. Run setup.bat first.
  pause
  exit /b 1
)
echo Running unit tests...
".venv\Scripts\python.exe" -m unittest discover -s tests -v > logs\unit_tests_log.txt 2>&1
set UT=%ERRORLEVEL%
type logs\unit_tests_log.txt
if not "%UT%"=="0" (
  echo.
  echo [FAILED] Unit tests failed ^(exit code %UT%^). See logs\unit_tests_log.txt
  pause
  exit /b %UT%
)
echo.
echo Rendering the 3-minute Egypt test video. This takes several minutes...
".venv\Scripts\python.exe" scripts\generate.py "Egypt: How the Nile Shaped a Nation" --minutes 3 > logs\test_render_log.txt 2>&1
set RC=%ERRORLEVEL%
type logs\test_render_log.txt
echo.
if not "%RC%"=="0" (
  echo [FAILED] Test render failed with exit code %RC%. Details: logs\test_render_log.txt
  pause
  exit /b %RC%
)
echo [OK] Test finished successfully. The video is in the output folder.
pause
exit /b 0
