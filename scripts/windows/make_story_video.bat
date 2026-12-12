@echo off
title GeoGlobeTales - story video (own voice-over)
rem Run from the repository root (two levels above this script).
cd /d "%~dp0..\.."
set STORY=%1
if "%STORY%"=="" set STORY=stories\yusuf_ibn_tashfin_ar.json
".venv\Scripts\python.exe" scripts\make_story_video.py "%STORY%" > logs\story_render_log.txt 2>&1
set RC=%ERRORLEVEL%
type logs\story_render_log.txt
if not "%RC%"=="0" (
  echo [FAILED] Story render failed with exit code %RC%.
  pause
  exit /b %RC%
)
echo [OK] Story video rendered and validated.
pause
exit /b 0
