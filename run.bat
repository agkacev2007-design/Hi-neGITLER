@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo Сначала запустите install.bat
    pause
    exit /b 1
)

if "%TELEGRAM_BOT_TOKEN%"=="" (
    echo Введите токен от @BotFather:
    set /p TELEGRAM_BOT_TOKEN=
)

venv\Scripts\python.exe bot.py
pause
