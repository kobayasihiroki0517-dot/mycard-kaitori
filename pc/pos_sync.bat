@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1] Check: make the change list and upload CSV (no changes to POS)
echo [2] Test: make an upload CSV with only 1 change
echo [3] Upload the latest CSV to POS (asks before uploading)
echo [4] Record the POS screens (inspect)
set /p m=Number: 
if "%m%"=="1" python pos_sync.py diff
if "%m%"=="2" python pos_sync.py diff --test 1
if "%m%"=="3" python pos_sync.py upload
if "%m%"=="4" python pos_sync.py inspect
pause
