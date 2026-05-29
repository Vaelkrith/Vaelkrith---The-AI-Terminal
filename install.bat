@echo off
title Vaelkrith - Setup
echo.
echo  ⚡ Vaelkrith — AI Terminal Setup
echo  ─────────────────────────────────
echo.

:: Install dependencies
echo  [1/3] Installing dependencies...
pip install prompt_toolkit rich httpx colorama pywinpty pystray Pillow -q
if %errorlevel% neq 0 (
    echo  ❌ Failed to install dependencies.
    pause
    exit /b 1
)
echo  ✅ Dependencies installed.

:: Get pythonw path and launch tray
echo  [2/3] Starting tray icon...
for /f "tokens=*" %%i in ('python -c "import sys; from pathlib import Path; print(Path(sys.executable).parent / 'pythonw.exe')"') do set PYTHONW=%%i
start "" "%PYTHONW%" "%~dp0vaelkrith_tray.pyw"
echo  ✅ Tray icon running.

:: Done
echo  [3/3] Done!
echo.
echo  ─────────────────────────────────
echo  Vaelkrith is now:
echo    • Running in your system tray (⚡ icon, bottom-right)
echo    • Set to auto-start when you log in
echo.
echo  • Right-click tray icon → Open Vaelkrith Terminal
echo  • Or run: python vaelkrith.py
echo  • To disable auto-start: right-click tray → uncheck "Start with Windows"
echo.
pause
