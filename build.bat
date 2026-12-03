@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -3 -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install -U pip
pip install -r requirements.txt
pip install pyinstaller>=6.0

if not exist "resources\app.ico" (
    echo Generating app icon...
    python tools\generate_app_icon.py
)

echo Building exe (may take a few minutes)...
pyinstaller --noconfirm --clean player.spec

if exist "dist\松林听歌.exe" (
    echo.
    echo Done: dist\松林听歌.exe
    echo Copy this file anywhere and double-click to run.
    echo Cache and config.json will be created next to the exe.
) else (
    echo Build failed.
    exit /b 1
)
endlocal