@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if errorlevel 1 exit /b 1

rem All comments in this file stay ASCII: cmd.exe parses bytes with the active
rem code page and multi-byte comment lines can be split into bogus commands.
rem Chinese output is printed by scripts\preflight_env.py instead.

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

rem ---- optional .env loading ----
rem Existing environment variables win; .env only fills the gaps.
rem Delayed expansion stays off so passwords keep their exclamation marks.
if not exist ".env" goto env_done
echo [W4] reading .env
for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do (
    if not "%%~A"=="" if not "%%~B"=="" if not defined %%~A set "%%~A=%%~B"
)
:env_done
set CR_PYTHON="%~dp0.venv\Scripts\python.exe"
set "CR_ISOLATED="
if exist "%~dp0.runtime\venv\.contract-review-ready" if exist "%~dp0.runtime\venv\Scripts\python.exe" (
    set CR_PYTHON="%~dp0.runtime\venv\Scripts\python.exe"
    set "CR_ISOLATED=1"
    goto venv_check
)
if /i "%~1"=="--check" goto venv_check

rem ---- conda (optional now, no longer a hard requirement) ----
if defined CONDA_BAT goto conda_found
for /f "delims=" %%I in ('where conda.bat 2^>nul') do if not defined CONDA_BAT set "CONDA_BAT=%%I"
if defined CONDA_BAT goto conda_found
for /f "delims=" %%I in ('where conda.exe 2^>nul') do if exist "%%~dpI..\condabin\conda.bat" set "CONDA_BAT=%%~dpI..\condabin\conda.bat"
if defined CONDA_BAT goto conda_found
if exist "%ProgramData%\anaconda3\condabin\conda.bat" set "CONDA_BAT=%ProgramData%\anaconda3\condabin\conda.bat"
if defined CONDA_BAT goto conda_found
echo [W4] conda not found; skipping activation and using the project .venv.
goto venv_check

:conda_found
if not exist "%CONDA_BAT%" (
    echo [W4] CONDA_BAT points to a missing file; skipping activation.
    goto venv_check
)
call "%CONDA_BAT%" activate base
if errorlevel 1 (
    echo [W4] conda base activation failed; continuing with the project .venv.
) else (
    echo [W4] conda base activated.
)

:venv_check
if not exist %CR_PYTHON% (
    echo [W4] Project environment missing. Run with Python 3.11+: python -B scripts\bootstrap.py
    exit /b 1
)
if /i "%~1"=="--check" goto check_only
if not defined CR_ISOLATED (
    call "%~dp0.venv\Scripts\activate.bat"
    if errorlevel 1 exit /b 1
)
if not defined CONTRACT_REVIEW_PORT set "CONTRACT_REVIEW_PORT=17860"
if not defined CONTRACT_REVIEW_HOST set "CONTRACT_REVIEW_HOST=127.0.0.1"

rem ---- preflight: database / JWT / OCR / bind address ----
%CR_PYTHON% -B scripts\preflight_env.py
rem Numbers verification is opt-in; failure stops before any database preparation.
if "%CONTRACT_REVIEW_VERIFY_NUMBERS%"=="1" if errorlevel 1 exit /b 1
rem ---- prepare database (create schema + migrate) before serving ----
%CR_PYTHON% -B scripts\prepare_database.py


%CR_PYTHON% -B -m src.api.app
exit /b %errorlevel%

:check_only
%CR_PYTHON% -B scripts\preflight_env.py --check
exit /b %errorlevel%
