@echo off
setlocal EnableExtensions EnableDelayedExpansion
title PaoloSoft Client - Aggiornamento GitHub

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
if exist "%ROOT%\..\..\ui\shell\bootstrap.py" (
    pushd "%ROOT%\..\.."
    set "ROOT=%CD%"
    popd
)
if not "%ROOT:~0,2%"=="\\" cd /d "%ROOT%"

if not exist "%ROOT%\deploy\client\Update-Client.ps1" (
    echo [ERRORE] Script "%ROOT%\deploy\client\Update-Client.ps1" non trovato.
    pause
    exit /b 1
)

(
set "GIT_BRANCH=main"
for /f "usebackq delims=" %%B in (`git -c safe.directory=* -C "%ROOT%" rev-parse --abbrev-ref HEAD 2^>nul`) do if not "%%B"=="HEAD" if not "%%B"=="cleaning" set "GIT_BRANCH=%%B"
git -c safe.directory=* -C "%ROOT%" config remote.origin.fetch "+refs/heads/*:refs/remotes/origin/*" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\deploy\client\Update-Client.ps1" -AppDir "%ROOT%" -DataDir "%ROOT%" -Branch "!GIT_BRANCH!" -LaunchAfter %*
set "UPD_EXIT=!ERRORLEVEL!"
if not "!UPD_EXIT!"=="0" (
    echo [ERRORE] Aggiornamento Client terminato con codice !UPD_EXIT!.
    pause
)
exit /b !UPD_EXIT!
)
