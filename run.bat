@echo off
title OpenCam Studio Pro by MOTAVAI
cd /d "%~dp0"
echo Starting OpenCam Studio Pro...
where python >nul 2>&1
if %errorlevel%==0 (
    python gui.py
) else (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" gui.py
)
pause
