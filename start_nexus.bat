@echo off
title MPR121 Nexus Application Suite
cd /d "%~dp0"
echo ========================================================
echo   MPR121 NEXUS :: Touch Control Suite
echo ========================================================
python -c "import uvicorn, fastapi, serial" 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Required Python packages not found.
    echo Installing requirements...
    pip install fastapi uvicorn websockets pyserial
)
echo Starting Nexus Server and Engine...
python server.py
pause
