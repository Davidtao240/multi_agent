@echo off
chcp 65001 >nul
REM 多智能体需求交付系统启动脚本
REM 使用方法: start.bat [backend|frontend|test|health|all]

cd /d "%~dp0"

if "%1"=="" goto :help
if "%1"=="backend" goto :backend
if "%1"=="frontend" goto :frontend
if "%1"=="test" goto :test
if "%1"=="health" goto :health
if "%1"=="all" goto :all

goto :help

:help
echo 使用方法: start.bat [backend^|frontend^|test^|health^|all]
echo.
echo 命令说明:
echo   backend  - 启动 FastAPI 后端服务
echo   frontend - 启动 Streamlit 前端
echo   test     - 运行测试
echo   health   - 检查后端健康状态
echo   all      - 同时启动前后端
goto :eof

:backend
echo === 启动 FastAPI 后端服务 ===
echo 访问地址: http://127.0.0.1:8000
echo API 文档: http://127.0.0.1:8000/docs
call conda activate multi_agent_v1
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
goto :eof

:frontend
echo === 启动 Streamlit 前端 ===
echo 访问地址: http://localhost:8501
call conda activate multi_agent_v1
streamlit run frontend/streamlit_app.py
goto :eof

:test
echo === 运行测试 ===
call conda activate multi_agent_v1
pytest tests\ -v
goto :eof

:health
echo === 检查后端服务状态 ===
curl -s http://127.0.0.1:8000/health 2>nul || echo 后端服务未启动
goto :eof

:all
echo === 同时启动前后端 ===
echo 请先启动后端: start.bat backend
echo 再打开新窗口启动前端: start.bat frontend
goto :eof
