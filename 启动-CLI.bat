@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   Recycling Agent - Chat Mode
echo   type /quit to exit
echo ========================================
echo.
python -m recycling_agent.cli
echo.
pause
