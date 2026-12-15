@echo off
rem One-click launcher for recording. ASCII only on purpose: Chinese text in .bat
rem gets garbled by the console codepage and users read it as a crash.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] .venv not found. Run: py -3 -m venv .venv
  pause
  exit /b 1
)

echo Starting ThesisBench on http://localhost:8501 ...
echo Keep this window open while recording. Close it to stop the app.
echo.

".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501

echo.
echo App stopped. If there is red text above, send a screenshot of it.
pause
