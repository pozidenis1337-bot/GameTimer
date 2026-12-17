@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ==========================================
echo          GAME TIMER - BUILD
echo ==========================================
where py >nul 2>nul
if errorlevel 1 (echo Не найден Python. Для сборки нужен Python 3.11+ & pause & exit /b 1)
py -3.11 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
python assets\generate_icon.py
pyinstaller --noconfirm --clean --windowed --onedir --contents-directory "_internal" --name GameTimer --icon assets\GameTimer.ico --add-data "assets;assets" --collect-all pystray --collect-all PIL --hidden-import=psutil --hidden-import=keyboard "ИП.py"
if errorlevel 1 (echo Ошибка сборки PyInstaller & pause & exit /b 1)
where ISCC >nul 2>nul
if errorlevel 1 (echo Не найден Inno Setup 6/7. Установите Inno Setup и повторите. & pause & exit /b 1)
ISCC installer\GameTimer.iss
if errorlevel 1 (echo Ошибка сборки установщика & pause & exit /b 1)
echo.
echo ГОТОВО: release\GameTimerSetup.exe
pause
