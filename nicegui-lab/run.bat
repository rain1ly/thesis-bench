@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 论文工坊 · NiceGUI 版   http://localhost:8600
echo 关掉这个窗口就停服务。
echo.
rem 优先用旁边的 .venv-nicegui；没有就退回本机工作区的 venv（小陈的机器）。
if exist "%~dp0.venv-nicegui\Scripts\python.exe" (
  "%~dp0.venv-nicegui\Scripts\python.exe" app.py
) else (
  "C:/Users/rei/WorkBuddy/2026-10-24-13-03-59/.venv-nicegui/Scripts/python.exe" app.py
)
pause
