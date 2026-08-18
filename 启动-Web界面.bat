@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting web service, browser will open automatically...
echo (Press Ctrl+C in the new window to stop)
start "" cmd /k "python -m recycling_agent.web_server"
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:8001
