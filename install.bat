@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo === Создание venv (если нет) ===
if not exist "venv\Scripts\python.exe" (
    python -m venv venv
)

echo === Установка зависимостей ===
echo Если pypi.org недоступен, используется зеркало...

venv\Scripts\python.exe -m pip install --upgrade pip --default-timeout=300 -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn
venv\Scripts\python.exe -m pip install -r requirements.txt --default-timeout=300 -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn

if errorlevel 1 (
    echo.
    echo ОШИБКА установки. Попробуйте вручную:
    echo   venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo.
echo === Готово! ===
echo Задайте токен и запустите run.bat
pause
