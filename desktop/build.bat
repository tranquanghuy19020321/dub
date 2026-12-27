@echo off
cd /d "%~dp0"
set "PATH=%PATH%;%USERPROFILE%\go\bin"
call wails build || goto fail
copy /y build\bin\DubStudio.exe ..\DubStudio.exe || goto fail
exit /b 0
:fail
echo Build loi
exit /b 1
