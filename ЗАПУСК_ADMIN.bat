@echo off
chcp 65001 >nul
cd /d "D:\ООО ИБС\Трейдеры"
call venv\Scripts\activate
echo.
echo ============================================================
echo   Запуск веб-интерфейса торгового бота
echo   После запуска откройте: http://localhost:5000
echo ============================================================
echo.
python bcs_bot_web.py
pause

