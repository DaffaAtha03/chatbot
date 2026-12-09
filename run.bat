@echo off
cd /d "%~dp0backend"
pip install -q -r requirements.txt
if "%ADMIN_TOKEN%"=="" set ADMIN_TOKEN=admin-demo
uvicorn main:app --host 0.0.0.0 --port 8000
