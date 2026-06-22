@echo off
chcp 65001 >nul
cd /d "c:\Users\Administrator\CodeBuddy\小程序开发\语文答题系统"
echo 正在启动语文答题系统...
echo.
py -m uvicorn app.main:app --host 0.0.0.0 --port 8001
pause
