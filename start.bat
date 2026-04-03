@echo off
chcp 65001 >nul
cd /d "%~dp0"

if "%1"=="" goto :help
if "%1"=="backend" goto :backend
if "%1"=="frontend" goto :frontend
if "%1"=="test" goto :test
if "%1"=="health" goto :health
if "%1"=="all" goto :all
goto :help

:help
echo Usage: start.bat [backend / frontend / test / health / all]
echo.
echo Commands:
echo   backend  - Start FastAPI backend (http://127.0.0.1:8000)
echo   frontend - Start Streamlit frontend (http://localhost:8501)
echo   test     - Run pytest
echo   health   - Check backend health
echo   all      - Show startup instructions
goto :eof

:backend
echo Starting FastAPI backend at http://127.0.0.1:8000
call conda activate multi_agent_v1
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
goto :eof

:frontend
echo Starting Streamlit frontend at http://localhost:8501
call conda activate multi_agent_v1
streamlit run frontend/streamlit_app.py
goto :eof

:test
echo Running tests...
call conda activate multi_agent_v1
pytest tests\ -v
goto :eof

:health
curl -s http://127.0.0.1:8000/health 2>nul || echo Backend not running
goto :eof

:all
echo To start both services:
echo 1. Run in window 1: start.bat backend
echo 2. Run in window 2: start.bat frontend
goto :eof
