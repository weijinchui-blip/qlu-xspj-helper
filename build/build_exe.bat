@echo off
chcp 65001 >nul
cd /d "%~dp0.."
python -m PyInstaller --noconfirm --clean --onefile ^
  --name qlu-xspj-helper ^
  --add-data "core.js;." ^
  --exclude-module tkinter ^
  desktop\main.py
if errorlevel 1 exit /b 1
if not exist "dist\config.json" copy /y "config.json" "dist\config.json" >nul
echo.
echo 构建完成：dist\qlu-xspj-helper.exe
