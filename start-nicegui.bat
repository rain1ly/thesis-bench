@echo off
setlocal
chcp 65001 >nul
title 论文工坊 · 一键启动

rem ── 已在跑就只开浏览器 ─────────────────────────────
netstat -ano | findstr ":8600.*LISTENING" >nul 2>&1
if %errorlevel%==0 (
  echo 服务已经在跑，直接打开 http://localhost:8600
  start "" http://localhost:8600
  timeout /t 2 >nul
  exit /b 0
)

rem ── 找一个「真的装了 nicegui」的 Python，而不是只看 venv 在不在 ──
set "PY="
call :try "%~dp0nicegui-lab\.venv\Scripts\python.exe"
if not defined PY call :try "%~dp0.venv\Scripts\python.exe"
if not defined PY call :try "%~dp0..\.venv-nicegui\Scripts\python.exe"

if not defined PY (
  echo.
  echo [启动失败] 没找到安装好依赖的 Python 环境。
  echo 请在仓库根目录执行一次：
  echo     python -m venv .venv
  echo     .venv\Scripts\pip install -r nicegui-lab\requirements.txt
  echo 然后重新双击本脚本；详细步骤见 README.md 第一节。
  pause
  exit /b 1
)

echo 正在启动论文工坊……服务窗口会最小化到任务栏，关掉那个窗口就是停服务。
cd /d "%~dp0nicegui-lab"
start "论文工坊服务" /min "%PY%" app.py

rem ── 等端口就绪（最多 30 秒）────────────────────────
set /a tries=0
:wait
timeout /t 1 >nul
netstat -ano | findstr ":8600.*LISTENING" >nul 2>&1
if %errorlevel%==0 goto ready
set /a tries+=1
if %tries% geq 30 (
  echo.
  echo 启动超时：30 秒内端口没就绪。请在 nicegui-lab 目录手动运行 "%PY%" app.py 看报错。
  pause
  exit /b 1
)
goto wait

:ready
start "" http://localhost:8600
echo 已就绪：http://localhost:8600
timeout /t 3 >nul
exit /b 0

:try
if defined PY goto :eof
if not exist "%~1" goto :eof
"%~1" -c "import nicegui" >nul 2>&1
if not errorlevel 1 set "PY=%~1"
goto :eof
