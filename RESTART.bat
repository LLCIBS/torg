@echo off
chcp 65001 >nul
echo.
echo ═══════════════════════════════════════════════════
echo  Перезапуск торгового бота
echo ═══════════════════════════════════════════════════
echo.

cd /d "D:\ООО ИБС\Трейдеры"

REM Остановка текущего процесса Python (bcs_bot_web.py)
echo Остановка текущего процесса...
taskkill /F /FI "WINDOWTITLE eq Administrator*" /FI "IMAGENAME eq python.exe" 2>nul
timeout /t 2 /nobreak >nul

REM Активация виртуального окружения и запуск
echo Запуск бота...
call venv\Scripts\activate.bat
python bcs_bot_web.py

pause

