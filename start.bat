@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if errorlevel 1 exit /b 1

if not exist ".runtime\tmp" mkdir ".runtime\tmp"
set "TEMP=%~dp0.runtime\tmp"
set "TMP=%TEMP%"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PIP_NO_CACHE_DIR=1"
set "PIP_CACHE_DIR=%~dp0.runtime\pip"
set "GRADIO_TEMP_DIR=%~dp0.runtime\gradio"
set "GRADIO_ANALYTICS_ENABLED=False"
set "HF_HOME=%~dp0.runtime\huggingface"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "XDG_CACHE_HOME=%~dp0.runtime\cache"
set "MPLCONFIGDIR=%~dp0.runtime\matplotlib"
set "LANGSMITH_TRACING=false"
set "LANGCHAIN_TRACING_V2=false"
if not defined CONTRACT_REVIEW_LLM_PROVIDER set "CONTRACT_REVIEW_LLM_PROVIDER=deepseek"
rem Model/protocol/base URL defaults are selected together by LLMConfig.
rem This script supplies no key and grants no request or spending authorization.

if defined CONDA_BAT goto conda_found
for /f "delims=" %%I in ('where conda.bat 2^>nul') do if not defined CONDA_BAT set "CONDA_BAT=%%I"
if defined CONDA_BAT goto conda_found
for /f "delims=" %%I in ('where conda.exe 2^>nul') do if exist "%%~dpI..\condabin\conda.bat" set "CONDA_BAT=%%~dpI..\condabin\conda.bat"
if defined CONDA_BAT goto conda_found
if exist "%ProgramData%\anaconda3\condabin\conda.bat" set "CONDA_BAT=%ProgramData%\anaconda3\condabin\conda.bat"
if defined CONDA_BAT goto conda_found
echo [W3] Conda not found. Set CONDA_BAT to the full path of condabin\conda.bat.
exit /b 1

:conda_found
if not exist "%CONDA_BAT%" (
    echo [W3] CONDA_BAT does not point to an existing file.
    exit /b 1
)
call "%CONDA_BAT%" activate base
if errorlevel 1 exit /b 1
echo [W3] Conda base activated.

if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [W3] Project environment missing. Run Python 3.11+ with: python -B scripts\bootstrap.py
    exit /b 1
)
call "%~dp0.venv\Scripts\activate.bat"
if errorlevel 1 exit /b 1
if not defined CONTRACT_REVIEW_PORT set "CONTRACT_REVIEW_PORT=17860"
echo [W3] Starting contract review at http://127.0.0.1:%CONTRACT_REVIEW_PORT%
echo [W3] Index preparation status is shown in the upload page. First preparation may take several minutes.
"%~dp0.venv\Scripts\python.exe" -B -m src.api.app
exit /b %errorlevel%
