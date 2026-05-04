@echo off
setlocal

cd /d "%~dp0"

py -3.10 -c "import PySide6, pyautogui, pyperclip" >nul 2>&1
if not errorlevel 1 (
  start "" py -3.10 app.py
  endlocal
  goto :eof
)

python -c "import PySide6, pyautogui, pyperclip" >nul 2>&1
if not errorlevel 1 (
  start "" python app.py
  endlocal
  goto :eof
)

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import PySide6, pyautogui, pyperclip" >nul 2>&1
  if not errorlevel 1 (
    start "" ".venv\Scripts\python.exe" app.py
    endlocal
    goto :eof
  )
)

echo Unable to start app.
echo Missing Python dependencies. Run install_requirements.bat first, or install:
echo   pip install -r requirements.txt
pause
endlocal
