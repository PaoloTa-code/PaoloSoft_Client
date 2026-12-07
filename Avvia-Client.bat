@echo off
setlocal EnableExtensions EnableDelayedExpansion
title PaoloSoft Client

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
if exist "%ROOT%\..\..\ui\shell\bootstrap.py" (
    pushd "%ROOT%\..\.."
    set "ROOT=%CD%"
    popd
)
if not "%ROOT:~0,2%"=="\\" cd /d "%ROOT%"

if not exist "%ROOT%\config.json" (
    if exist "%ROOT%\config.example.json" (
        copy /Y "%ROOT%\config.example.json" "%ROOT%\config.json" >nul
        echo [INFO] Creato "%ROOT%\config.json" dal modello predefinito.
    )
)

set "VENV_PY=%ROOT%\venv\Scripts\python.exe"
set "VENV_PYW=%ROOT%\venv\Scripts\pythonw.exe"
if not exist "%VENV_PY%" (
    echo [1/2] Prima configurazione PaoloSoft Client: creazione virtualenv in "%ROOT%\venv"...
    set "BASE_PY="
    where py >nul 2>&1
    if not errorlevel 1 (
        for /f "usebackq delims=" %%P in (`py -3 -c "import sys; print(sys.executable)" 2^>nul`) do set "BASE_PY=%%P"
    )
    if "!BASE_PY!"=="" (
        where python >nul 2>&1
        if not errorlevel 1 (
            for /f "usebackq delims=" %%P in (`python -c "import sys; print(sys.executable)" 2^>nul`) do set "BASE_PY=%%P"
        )
    )
    if "!BASE_PY!"=="" (
        echo [ERRORE] Python 3.12+ non trovato nel PATH. Installa Python x64 e riprova.
        pause
        exit /b 1
    )
    "!BASE_PY!" -m venv "%ROOT%\venv"
    if errorlevel 1 (
        echo [ERRORE] Creazione virtualenv Client fallita.
        pause
        exit /b 1
    )
    "%VENV_PY%" -m pip install --upgrade pip --quiet
)

set "REQ_FILE=%ROOT%\requirements-client.txt"
if not exist "%REQ_FILE%" set "REQ_FILE=%ROOT%\requirements.txt"
if exist "%REQ_FILE%" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$req='%REQ_FILE%'; $stamp='%ROOT%\.deps_hash'; $h=(Get-FileHash -Path $req -Algorithm SHA256).Hash.ToLowerInvariant(); $old=if(Test-Path $stamp){(Get-Content -Path $stamp -Raw -Encoding UTF8).Trim().ToLowerInvariant()}else{''}; if($h -ne $old){exit 2}else{exit 0}"
    if errorlevel 2 (
        echo [2/2] Installazione/aggiornamento pacchetti Thin Client ^(PyQt6 / httpx^)...
        "%VENV_PY%" -m pip install -r "%REQ_FILE%"
        if errorlevel 1 (
            echo [ERRORE] Installazione dipendenze pip Client fallita.
            pause
            exit /b 1
        )
        powershell -NoProfile -ExecutionPolicy Bypass -Command "$h=(Get-FileHash -Path '%REQ_FILE%' -Algorithm SHA256).Hash.ToLowerInvariant(); [System.IO.File]::WriteAllText('%ROOT%\.deps_hash', $h, (New-Object System.Text.UTF8Encoding($false)))"
    ) else if errorlevel 1 (
        echo [AVVISO] Impossibile calcolare hash dipendenze via PowerShell; proseguo con l'avvio.
    )
)

set "PAOLOSOFT_FORCE_HTTP_CLIENT=1"
if exist "%ROOT%\config.json" set "PAOLOSOFT_CLIENT_CONFIG_PATH=%ROOT%\config.json"
if exist "%VENV_PYW%" (
    if "%ROOT:~0,2%"=="\\" (
        start "" "%VENV_PYW%" "%ROOT%\main.py" %*
    ) else (
        start "" /D "%ROOT%" "%VENV_PYW%" "%ROOT%\main.py" %*
    )
    exit /b 0
)

"%VENV_PY%" "%ROOT%\main.py" %*
exit /b %ERRORLEVEL%
