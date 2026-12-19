@echo off
setlocal

:: -----------------------------------------------------------------------------
:: Dieu huong khoi chay tren Windows:
:: - Khi chay tu CLI (CMD / PowerShell), qua Remote (WinRM / SSH), hoac co tham so:
::   -> Chay truc tiep tai console hien tai (Headless CLI / Web tuy co), KHONG bat cua so moi.
:: - Khi nguoi dung Double-click file .bat tu Windows Explorer (khong tham so):
::   -> Khoi chay giao dien Web mac dinh tren trinh duyet Windows (127.0.0.1:8765).
:: -----------------------------------------------------------------------------

:: [1] Da o trong Terminal wrapper hoac bien danh dau
if defined JA_IN_TERMINAL goto launch
if /i "%~1"=="--in-terminal" goto launch
if defined WT_SESSION goto launch

:: [2] Co tham so truyen vao tu dong lenh (CLI args) -> Chay truc tiep tai console hien tai
if not "%~1"=="" goto launch

:: [3] Phien lam viec tu xa hoac non-interactive (SSH, WinRM) -> Chay truc tiep tai console hien tai
if defined SSH_CLIENT goto launch
if defined SSH_CONNECTION goto launch
if defined SSH_TTY goto launch
if not defined SESSIONNAME goto launch

:: [4] Kiem tra co phai double-click tu Windows Explorer khong
:: Khi double-click tu Explorer, Windows luon truyen: cmd /c ""duong_dan_file.bat" "
echo %cmdcmdline% | findstr /i /c:"/c \"\"" >nul
if errorlevel 1 goto launch

:: [5] Nguoi dung Double-click tu Explorer: Uu tien Windows Terminal (wt.exe) neu co
where.exe wt.exe >nul 2>&1
if errorlevel 1 goto launch
wt.exe -w new -d "%~dp0" cmd.exe /d /c "\"%~f0\" --in-terminal %*"
if not errorlevel 1 exit /b 0

:launch
cd /d "%~dp0"
chcp 65001 >nul
title JA_MFG_Log_Extractor v1.9.2 - Web UI ^& Headless CLI
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH="

:: Tu dong nhan dien Python Runtime:
:: Chi uu tien python_runtime noi bo khi co du Lib\http\server.py cho Web Server; neu thieu thi fallback python he thong
set "PY_EXE=python"
if exist "%~dp0dist\python_runtime\python.exe" if exist "%~dp0dist\python_runtime\Lib\http\server.py" set "PY_EXE=%~dp0dist\python_runtime\python.exe"
if exist "%~dp0python_runtime\python.exe" if exist "%~dp0python_runtime\Lib\http\server.py" set "PY_EXE=%~dp0python_runtime\python.exe"

set "LAUNCH_ARGS=%*"
if "%~1"=="" set "LAUNCH_ARGS=--web"
if /i "%~1"=="--in-terminal" if "%~2"=="" set "LAUNCH_ARGS=--web"

"%PY_EXE%" -B "%~dp0extract_mfg_logs.py" %LAUNCH_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"

if %EXIT_CODE% neq 0 (
    echo.
    echo [THONG BAO] Co loi xay ra trong qua trinh thuc thi [Exit Code: %EXIT_CODE%].
)

:: Headless CLI hoac non-interactive: luon thoat ngay, khong pause.
:: Web UI (double-click tu Explorer): chi pause khi co loi (EXIT_CODE != 0) de xem thong bao.
if not defined SESSIONNAME goto finish
if not "%~1"=="" if /i not "%~1"=="--in-terminal" goto finish
if %EXIT_CODE% equ 0 goto finish
echo.
pause

:finish
exit /b %EXIT_CODE%
