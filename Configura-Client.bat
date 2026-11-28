@echo off
setlocal EnableExtensions EnableDelayedExpansion
title PaoloSoft Client - Configurazione Rapida

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
if exist "%ROOT%\..\..\ui\shell\bootstrap.py" (
    pushd "%ROOT%\..\.."
    set "ROOT=%CD%"
    popd
)
cd /d "%ROOT%"

if not exist "%ROOT%\deploy\client\Setup-Client.ps1" (
    echo [ERRORE] Script "%ROOT%\deploy\client\Setup-Client.ps1" non trovato.
    pause
    exit /b 1
)

(
set "GIT_BRANCH=main"
for /f "usebackq delims=" %%B in (`git -C "%ROOT%" rev-parse --abbrev-ref HEAD 2^>nul`) do if not "%%B"=="HEAD" if not "%%B"=="cleaning" set "GIT_BRANCH=%%B"
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\deploy\client\Setup-Client.ps1" -ClientDir "%ROOT%" -Branch "!GIT_BRANCH!" %*
set "UPD_EXIT=!ERRORLEVEL!"
if "!UPD_EXIT!"=="0" (
    echo.
    echo [OK] PaoloSoft Client configurato.
) else (
    echo.
    echo [ERRORE] Configurazione Client terminata con codice !UPD_EXIT!.
    pause
)
exit /b !UPD_EXIT!
)
