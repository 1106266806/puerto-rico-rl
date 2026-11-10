@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist "portable\host\python.exe" goto missing_python
"portable\host\python.exe" -I -B -X utf8 scripts\start_portable_battle.py %*
set "BATTLE_RESULT=%ERRORLEVEL%"
goto finish

:missing_python
echo Bundled Python is missing. Extract the entire offline archive and try again.
set "BATTLE_RESULT=1"

:finish
popd
if not "%BATTLE_RESULT%"=="0" pause
exit /b %BATTLE_RESULT%
