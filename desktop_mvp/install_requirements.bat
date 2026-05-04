@echo off
setlocal

cd /d "%~dp0"

set "PYTHON_CMD=py -3.10"
%PYTHON_CMD% -c "import sys" >nul 2>&1
if errorlevel 1 (
  set "PYTHON_CMD=python"
  python -c "import sys" >nul 2>&1
  if errorlevel 1 (
    echo Unable to find Python. Install Python 3.10 or make sure py.exe is available.
    exit /b 1
  )
)

set "CREATE_VENV=0"
if not exist ".venv\Scripts\python.exe" (
  set "CREATE_VENV=1"
) else (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
  if errorlevel 1 set "CREATE_VENV=1"
)

if "%CREATE_VENV%"=="1" (
  if exist ".venv" rmdir /s /q ".venv"
  %PYTHON_CMD% -m venv .venv
  if errorlevel 1 exit /b 1
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 exit /b 1

python -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

echo.
echo Requirements installed.
echo Run start_app.bat to launch the app.

endlocal
