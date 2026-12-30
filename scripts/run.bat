@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Khong tim thay Python 3.11+ trong PATH.
    echo Tai Python tai: https://www.python.org/downloads/ (nho tich "Add python.exe to PATH")
    pause
    exit /b 1
)

echo [INFO] Kiem tra & cai thu vien tu requirements.txt...
python -m pip install --quiet -r requirements.txt

if not exist ".env" (
    echo [INFO] Chua co .env — mo trinh cai dat nhanh 3 buoc (khong can sua file)...
    python main.py --setup
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

echo [OK] Khoi dong HSA Exam Slot Monitor (Discord + Multi-Account)...
echo      Dashboard: http://127.0.0.1:8000
start "" http://127.0.0.1:8000
python main.py
pause
