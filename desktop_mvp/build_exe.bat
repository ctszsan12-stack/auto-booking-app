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

%PYTHON_CMD% -m pip install --upgrade pip
if errorlevel 1 exit /b 1

%PYTHON_CMD% -m pip install -r requirements.txt -r requirements-build.txt
if errorlevel 1 exit /b 1

%PYTHON_CMD% -m unittest discover -s tests
if errorlevel 1 exit /b 1

if exist "build\TimedClickerMVP" (
  attrib -R "build\TimedClickerMVP\*" /S /D >nul 2>&1
  rmdir /S /Q "build\TimedClickerMVP"
)

%PYTHON_CMD% -m PyInstaller --noconfirm TimedClickerMVP.spec
if errorlevel 1 exit /b 1

echo.
echo Build finished. Check dist\TimedNightlyLoginTool.exe

endlocal
