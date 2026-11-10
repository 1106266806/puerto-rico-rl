@echo off
setlocal
pushd "%~dp0" || exit /b 1
where py.exe >nul 2>&1 || goto path_python
py.exe -3.14 -I -c "import sys; sys.exit(sys.version_info[:2] != (3, 14))" >nul 2>&1 || goto path_python
py.exe -3.14 -I -B scripts\start_portable_battle.py %*
set "BATTLE_RESULT=%ERRORLEVEL%"
goto finish

:path_python
where python.exe >nul 2>&1 || goto missing_python
python.exe -I -B scripts\start_portable_battle.py %*
set "BATTLE_RESULT=%ERRORLEVEL%"
goto finish

:missing_python
echo Install Python 3.14 x64 from python.org and run this launcher again.
set "BATTLE_RESULT=1"

:finish
popd
if not "%BATTLE_RESULT%"=="0" pause
exit /b %BATTLE_RESULT%
