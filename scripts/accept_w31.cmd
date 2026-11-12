@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
pushd "%~dp0.."
".venv\Scripts\python.exe" -B scripts\w31_delivery_walkthrough.py --run %*
set "w31_exit=%ERRORLEVEL%"
popd
exit /b %w31_exit%
