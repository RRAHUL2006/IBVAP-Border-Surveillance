@echo off
cd /d "%~dp0"
start "IBVAP Investigation API" cmd /k ""C:\Users\R RAHUL\AppData\Local\Programs\Python\Python310\python.exe" -m uvicorn api.main:app --host 127.0.0.1 --port 8000"
timeout /t 2 /nobreak >nul
"C:\Users\R RAHUL\AppData\Local\Programs\Python\Python310\python.exe" dashboard.py
