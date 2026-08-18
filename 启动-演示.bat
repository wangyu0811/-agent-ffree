@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   Recycling Agent - Auto Demo (4 scenes)
echo ========================================
echo.
python demo.py
echo.
pause
