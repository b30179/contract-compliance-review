@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if errorlevel 1 exit /b 1
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "PYTHONDONTWRITEBYTECODE=1"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Project environment missing. See docs for setup instructions.
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -B "%~dp0scripts\launch_project.py" %*
set "launch_exit=%errorlevel%"
if not "%launch_exit%"=="0" pause
exit /b %launch_exit%
