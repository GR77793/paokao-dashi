@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\排考大师.exe" del /f /q "dist\排考大师.exe"
python -m PyInstaller --noconfirm --windowed --onefile --name "排考大师" --add-data "ui;ui" app.py
echo.
echo 打包完成：dist\排考大师.exe
pause
