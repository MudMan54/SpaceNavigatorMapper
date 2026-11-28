@echo off
rem Start SpaceNavigator Mapper with a console window, so startup messages and
rem errors stay visible. The startup log is in %LOCALAPPDATA%\SpaceNavigatorMapper.
rem v108.206: the Mapper always runs as administrator, so this console asks
rem Windows for administrator rights first; the Mapper then starts in it.
fltmc >nul 2>&1
if errorlevel 1 (
    echo SpaceNavigator Mapper runs as administrator: Windows asks first.
    if "%~1"=="" (
        powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    ) else (
        powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs -ArgumentList '%*'"
    )
    if errorlevel 1 pause
    exit /b
)
cd /d "%~dp0"
py -3 main.py %*
echo.
echo Exit code: %ERRORLEVEL%
pause
