@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 论文工坊 · ThesisBench   http://localhost:8600
echo 关掉这个窗口就停服务。
echo.

rem 优先用 nicegui-lab 下的 .venv；没有就退回仓库根 .venv；再没有就用系统 python
set PY=python
if exist "%~dp0.venv\Scripts\python.exe" set PY="%~dp0.venv\Scripts\python.exe"
if exist "%~dp0..\.venv\Scripts\python.exe" set PY="%~dp0..\.venv\Scripts\python.exe"

%PY% app.py
