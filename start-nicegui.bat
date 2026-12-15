@echo off
chcp 65001 >nul
title 论文工坊 · 一键启动

rem ── 已在跑就只开浏览器 ─────────────────────────────
netstat -ano | findstr ":8600.*LISTENING" >nul 2>&1
if %errorlevel%==0 (
  echo 服务已经在跑，直接打开 http://localhost:8600
  start "" http://localhost:8600
  timeout /t 2 >nul
  exit /b
)

echo 正在启动论文工坊……服务窗口会最小化到任务栏，关掉那个窗口就是停服务。
cd /d "%~dp0nicegui-lab"

rem 优先用旁边的 .venv-nicegui；没有就退回本机工作区的 venv（小陈的机器）
if exist "%~dp0nicegui-lab\.venv-nicegui\Scripts\python.exe" (
  set PY=%~dp0nicegui-lab\.venv-nicegui\Scripts\python.exe
) else (
  set PY=C:\Users\rei\WorkBuddy\2026-10-24-13-03-59\.venv-nicegui\Scripts\python.exe
)

start "论文工坊服务" /min "%PY%" app.py

rem ── 等端口就绪（最多 30 秒）────────────────────────
set /a tries=0
:wait
timeout /t 1 >nul
netstat -ano | findstr ":8600.*LISTENING" >nul 2>&1
if %errorlevel%==0 goto ready
set /a tries+=1
if %tries% geq 30 (
  echo 启动超时：30 秒内端口没就绪。在 nicegui-lab 目录手动跑 python app.py 看报错。
  pause
  exit /b 1
)
goto wait

:ready
start "" http://localhost:8600
echo 已就绪：http://localhost:8600
timeout /t 3 >nul
