@echo off
title OpenCam Studio Pro - Standalone EXE Builder (by MOTAVAI)
cd /d "%~dp0"
echo Building OpenCamStudioPro.exe with PyInstaller...
set PY_CMD=python
where python >nul 2>&1
if not %errorlevel%==0 set PY_CMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"

%PY_CMD% -m PyInstaller ^
  --noconfirm --onedir --windowed --name "OpenCamStudioPro" ^
  --add-data "mobile.html;." ^
  --add-data "models;models" ^
  --hidden-import "pyvirtualcam" ^
  --hidden-import "sounddevice" ^
  --hidden-import "mediapipe" ^
  --hidden-import "aiortc" ^
  --hidden-import "av" ^
  gui.py
echo.
echo Build finished! Check dist\OpenCamStudioPro\OpenCamStudioPro.exe
pause
