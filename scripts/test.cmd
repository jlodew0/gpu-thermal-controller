@echo off
setlocal
for /f "usebackq tokens=*" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%i"
if not defined VSROOT exit /b 1
call "%VSROOT%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
call :suite normal || exit /b 1
call :suite bench /DBENCH_HANG_AT_50 || exit /b 1
exit /b 0

:suite
cl /nologo /std:c11 /W4 /WX /D_CRT_SECURE_NO_WARNINGS %2 %3 /Ifirmware /Fobuild\ /Febuild\test-%1.exe tests\firmware\controller.c firmware\control.c firmware\protocol.c || exit /b 1
build\test-%1.exe
exit /b %errorlevel%
