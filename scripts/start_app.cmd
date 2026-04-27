@echo off
setlocal
for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
set "PYTHONW=%PROJECT_ROOT%\.venv\Scripts\pythonw.exe"
set "PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"

if exist "%PYTHONW%" (
  start "" /b "%PYTHONW%" "%PROJECT_ROOT%\scripts\start_app.py"
  exit /b 0
)

if exist "%PYTHON%" (
  start "" /min "%PYTHON%" "%PROJECT_ROOT%\scripts\start_app.py"
)

exit /b 0
