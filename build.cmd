@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    if exist "%LocalAppData%\Programs\Python\Python313\python.exe" (
        "%LocalAppData%\Programs\Python\Python313\python.exe" -m venv .venv
    ) else (
        py -3.13 -m venv .venv || python -m venv .venv
    )
)
if not exist ".venv\Scripts\python.exe" goto :failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :failed
".venv\Scripts\python.exe" -m PyInstaller --noconfirm wingman\CodexWingman.spec || goto :failed
echo Built "%CD%\dist\CodexWingman.exe"
exit /b 0

:failed
echo Build failed. Check Python 3.13 x64, Tk, and package installation.
pause
exit /b 1
