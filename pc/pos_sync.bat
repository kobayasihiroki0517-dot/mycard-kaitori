@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1] Check: compare POS prices with the web price list (no changes to POS)
echo [2] First time only: record the POS screens (inspect)
set /p m=Number: 
if "%m%"=="1" python pos_sync.py diff
if "%m%"=="2" python pos_sync.py inspect
pause
