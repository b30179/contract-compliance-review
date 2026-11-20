@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if errorlevel 1 exit /b 1
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "CR_PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%~dp0.runtime\venv\.contract-review-ready" if exist "%~dp0.runtime\venv\Scripts\python.exe" set "CR_PYTHON=%~dp0.runtime\venv\Scripts\python.exe"
if not exist "%CR_PYTHON%" (
    echo Project environment missing. See docs for setup instructions.
    pause
    exit /b 1
)
"%CR_PYTHON%" -B "%~dp0scripts\launch_project.py" %*
set "launch_exit=%errorlevel%"
if not "%launch_exit%"=="0" pause
exit /b %launch_exit%
