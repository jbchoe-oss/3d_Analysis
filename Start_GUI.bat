@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements-gui.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" gui.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python 3.12, the installation log and network access.
pause
exit /b 1
