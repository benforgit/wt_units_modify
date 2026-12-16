@echo off
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
pushd "%~dp0" || exit /b 1
where py >nul 2>&1
if errorlevel 1 (
  python -X utf8 main.py %*
) else (
  py -3 -X utf8 main.py %*
)
set "err=%errorlevel%"
if not "%err%"=="0" echo Run failed. Check the input and Python 3.10+ installation.
popd
pause
exit /b %err%
