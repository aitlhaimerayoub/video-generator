@echo off
title GeoGlobeTales - Short FR "L'appel venu de l'au-dela"
rem Run from the repository root (two levels above this script).
cd /d "%~dp0..\.."
setlocal
set VOICE=fr_FR-gilles-low
set VDIR=data\voices
set HF=https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/gilles/low

echo === 1/3  Voix francaise locale (Piper %VOICE%, jeu de donnees CC0) ===
if not exist "%VDIR%" mkdir "%VDIR%"
if exist "%VDIR%\%VOICE%.onnx" if exist "%VDIR%\%VOICE%.onnx.json" goto voice_ok
echo Telechargement unique de la voix (environ 30-60 Mo)...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ProgressPreference='SilentlyContinue'; $ErrorActionPreference='Stop';" ^
  "Invoke-WebRequest '%HF%/%VOICE%.onnx' -OutFile '%VDIR%\%VOICE%.onnx';" ^
  "Invoke-WebRequest '%HF%/%VOICE%.onnx.json' -OutFile '%VDIR%\%VOICE%.onnx.json';" ^
  "Invoke-WebRequest '%HF%/MODEL_CARD' -OutFile '%VDIR%\%VOICE%.MODEL_CARD.txt'"
if errorlevel 1 (
  echo [ECHEC] Telechargement de la voix impossible. Verifiez la connexion Internet puis relancez.
  pause
  exit /b 2
)
:voice_ok
echo Voix installee: %VDIR%\%VOICE%.onnx

echo === 2/3  Construction du scenario ===
".venv\Scripts\python.exe" stories\build_appel_short.py || (echo [ECHEC] scenario & pause & exit /b 1)

echo === 3/3  Rendu video (narration, musique, effets, sous-titres) - environ 10 a 20 minutes ===
".venv\Scripts\python.exe" -u scripts\make_story_video.py stories\appel_au_dela_fr.json > logs\appel_render_log.txt 2>&1
set RC=%ERRORLEVEL%
".venv\Scripts\python.exe" stories\appel_thumbnail.py >> logs\appel_render_log.txt 2>&1
type logs\appel_render_log.txt
if not "%RC%"=="0" (
  echo.
  echo [ECHEC] Le rendu a echoue ^(code %RC%^). Envoyez logs\appel_render_log.txt.
  pause
  exit /b %RC%
)
echo.
echo [OK] Video prete: output\Appel_Au_Dela_Short\final_short.mp4
explorer "output\Appel_Au_Dela_Short"
pause
exit /b 0
