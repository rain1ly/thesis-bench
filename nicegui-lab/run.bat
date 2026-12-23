@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo 论文工坊 · ThesisBench   http://localhost:8600
echo 关掉这个窗口就停服务。
echo.

set "PY="
call :try "%~dp0.venv\Scripts\python.exe"
if not defined PY call :try "%~dp0..\.venv\Scripts\python.exe"
if not defined PY call :try "%~dp0..\.venv-nicegui\Scripts\python.exe"
if not defined PY (
  python -c "import nicegui" >nul 2>&1
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [启动失败] 没找到安装好依赖的 Python 环境。
  echo 请先执行：pip install -r requirements.txt
  pause
  exit /b 1
)

"%PY%" app.py
pause
exit /b 0

:try
if defined PY goto :eof
if not exist "%~1" goto :eof
"%~1" -c "import nicegui" >nul 2>&1
if not errorlevel 1 set "PY=%~1"
goto :eof
