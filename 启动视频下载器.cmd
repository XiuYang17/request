@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" if exist ".venv\ready" goto launch
where py.exe >nul 2>nul
if errorlevel 1 (
    python setup_dependencies.py
) else (
    py -3 setup_dependencies.py
)
if errorlevel 1 (
    pause
    exit /b 1
)

:launch
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0app.py"
