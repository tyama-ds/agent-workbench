@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 9
if not exist ".venv\Scripts\python.exe" goto startup
if not exist "bridge_check.py" goto startup
".venv\Scripts\python.exe" -I -S -B "bridge_check.py" --batch
set "rc=%errorlevel%"
if "%rc%"=="9" goto done
if "%rc%"=="10" goto result
if "%rc%"=="11" goto result
if "%rc%"=="12" goto result
if "%rc%"=="13" goto result
:startup
echo Diagnostic failed to start. Check AWB setup and both files beside Launch.bat.
set "rc=9"
goto done
:result
set /a rc-=10
if "%rc%"=="3" echo WARNING: previous window errors.
:done
echo Exit: %rc%
pause
popd
exit /b %rc%
