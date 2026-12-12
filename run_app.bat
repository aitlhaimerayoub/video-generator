@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo The app is not installed yet. Running setup first...
  call setup.bat
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0scripts\app_gui.py"
