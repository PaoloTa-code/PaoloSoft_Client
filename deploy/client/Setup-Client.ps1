<#
.SYNOPSIS
    PaoloSoft Client — Setup / Configurazione Rapida 1-Click (zero parametri obbligatori).

.DESCRIPTION
    Eseguibile direttamente dopo `git pull` dentro `PaoloSoft_client`:
      1. Aggiorna il codice da GitHub (`main`) se la worktree e' pulita e sincronizza i `.bat` in root.
      2. Crea/aggiorna `venv` leggero con `requirements-client.txt` (solo PyQt6 + httpx).
      3. Rileva automaticamente la configurazione del Server da:
         - eventuale `client_production_config.json` copiato nella cartella Client o sul Desktop, oppure
         - `config.json` gia' configurato, oppure
         - eventuale cartella Server locale (`PaoloSoft_server` / `PaoloSoft_server2`) sullo stesso PC,
         chiedendo interattivamente solo IP Server e API Token se ancora mancanti.
      4. Scrive `config.json` (UTF-8 senza BOM), crea il collegamento Desktop e avvia PaoloSoft Client.

.EXAMPLE
    .\deploy\client\Setup-Client.ps1
#>

[CmdletBinding()]
param(
    [string]$ServerHost = "",
    [int]$Port = 27400,
    [string]$ApiToken = "",
    [string]$Branch = "",
    [string]$ClientDir = "",
    [string]$ProfileName = "",
    [string]$HotelName = "",
    [switch]$SkipPull,
    [switch]$SkipShortcut,
    [switch]$SkipLaunch
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [Parameter(Mandatory = $true)][string[]]$Args,
        [string]$FailureMessage = "Comando fallito"
    )
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Exe @Args
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    if ($code -ne 0) {
        throw "$FailureMessage (exit=$code)"
    }
}

function Write-Utf8NoBom {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Content
    )
    $absPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($absPath, $Content, $utf8NoBom)
}

function Read-JsonUtf8Safe {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path $Path)) {
        return $null
    }
    try {
        return (Get-Content -Path $Path -Raw -Encoding UTF8 | ConvertFrom-Json)
    } catch {
        return $null
    }
}

function Find-BasePython {
    foreach ($probe in @(
        @{ Exe = "py"; Args = @("-3", "-c", "import sys; print(sys.executable)") },
        @{ Exe = "python"; Args = @("-c", "import sys; print(sys.executable)") }
    )) {
        if (Get-Command $probe.Exe -ErrorAction SilentlyContinue) {
            $out = (& $probe.Exe @($probe.Args) 2>$null | Select-Object -Last 1)
            if ($LASTEXITCODE -eq 0 -and $out) {
                $cand = $out.ToString().Trim()
                if ($cand -and (Test-Path $cand) -and ($cand -notmatch "WindowsApps\\python")) {
                    return $cand
                }
            }
        }
    }
    throw "Python 3.12+ non trovato nel PATH. Installa Python x64 e riprova."
}

function Resolve-NormalizedServerUrl {
    param(
        [string]$RawHostOrUrl,
        [int]$DefaultPort = 27400
    )
    $val = ($RawHostOrUrl | Out-String).Trim()
    if (-not $val) {
        return ""
    }
    if ($val -match "^https?://") {
        $uri = [Uri]$val
        if ($uri.IsDefaultPort -and -not ($val -match ":\d+")) {
            return "$($uri.Scheme)://$($uri.Host):$DefaultPort"
        }
        return $val.TrimEnd('/')
    }
    if ($val -match "^([^/:]+):(\d+)$") {
        return "http://$val"
    }
    return "http://${val}:${DefaultPort}"
}

$DesktopRoot = if (Test-Path (Join-Path $env:USERPROFILE "Desktop")) {
    Join-Path $env:USERPROFILE "Desktop"
} else {
    [Environment]::GetFolderPath("Desktop")
}

if (-not $ClientDir -or -not $ClientDir.Trim()) {
    $candidateRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    if ((Test-Path (Join-Path $candidateRoot "ui\shell\bootstrap.py")) -and -not (Test-Path (Join-Path $candidateRoot "microservices\server\app.py"))) {
        $ClientDir = $candidateRoot
    } else {
        $ClientDir = Join-Path $DesktopRoot "PaoloSoft_client"
    }
}
$ClientDir = [System.IO.Path]::GetFullPath($ClientDir).TrimEnd('\')

if (-not $Branch -or -not $Branch.Trim()) {
    try {
        $detected = (& git -C $ClientDir rev-parse --abbrev-ref HEAD 2>$null | Out-String).Trim()
        if ($detected -and $detected -ne "HEAD" -and $detected -ne "cleaning") {
            $Branch = $detected
        } else {
            $Branch = "main"
        }
    } catch {
        $Branch = "main"
    }
}

Write-Host ""
Write-Host "============================================================================" -ForegroundColor Cyan
Write-Host " PaoloSoft Client — Configurazione Rapida" -ForegroundColor Cyan
Write-Host " Cartella Client : $ClientDir" -ForegroundColor Green
Write-Host " Branch Git      : $Branch" -ForegroundColor Green
Write-Host "============================================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Aggiorna repository Git Client se presente e pulito
if (-not $SkipPull -and (Test-Path (Join-Path $ClientDir ".git")) -and (Get-Command git -ErrorAction SilentlyContinue)) {
    $dirty = (& git -C $ClientDir status --porcelain 2>$null | Out-String).Trim()
    if (-not $dirty) {
        Write-Host "[1/4] Aggiornamento codice Client da GitHub (origin/$Branch)..." -ForegroundColor Green
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            & git -C $ClientDir config remote.origin.fetch "+refs/heads/*:refs/remotes/origin/*" 2>$null | Out-Null
            & git -C $ClientDir fetch --quiet origin "+refs/heads/${Branch}:refs/remotes/origin/${Branch}" 2>$null | Out-Null
            $fetchExit = $LASTEXITCODE
        } finally {
            $ErrorActionPreference = $prevEap
        }
        if ($fetchExit -eq 0) {
            Invoke-Checked -Exe "git" -Args @("-C", $ClientDir, "checkout", "-B", $Branch, "origin/$Branch") -FailureMessage "git checkout Client fallito"
            Invoke-Checked -Exe "git" -Args @("-C", $ClientDir, "reset", "--hard", "origin/$Branch") -FailureMessage "git reset Client fallito"
        } else {
            Write-Warning "GitHub non raggiungibile al momento; uso i file locali."
        }
    } else {
        Write-Warning "Worktree modificata localmente; salto git pull in sicurezza."
    }
}

foreach ($batName in @("Avvia-Client.bat", "Aggiorna-Client.bat", "Configura-Client.bat")) {
    $srcBat = Join-Path $ClientDir "deploy\client\$batName"
    $dstBat = Join-Path $ClientDir $batName
    if (Test-Path $srcBat) {
        Copy-Item -Path $srcBat -Destination $dstBat -Force
    }
}

# 2. Virtualenv & dipendenze Client
$VenvDir = Join-Path $ClientDir "venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$VenvPythonW = Join-Path $VenvDir "Scripts\pythonw.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[2/4] Creazione virtualenv Thin Client in $VenvDir..." -ForegroundColor Green
    $basePy = Find-BasePython
    Invoke-Checked -Exe $basePy -Args @("-m", "venv", $VenvDir) -FailureMessage "Creazione virtualenv Client fallita"
    & $VenvPython -m pip install --upgrade pip --quiet 2>$null | Out-Null
}

$reqFile = Join-Path $ClientDir "requirements-client.txt"
if (-not (Test-Path $reqFile)) {
    $reqFile = Join-Path $ClientDir "requirements.txt"
}
if (Test-Path $reqFile) {
    $newHash = (Get-FileHash -Path $reqFile -Algorithm SHA256).Hash.ToLowerInvariant()
    $stampFile = Join-Path $ClientDir ".deps_hash"
    $oldHash = if (Test-Path $stampFile) { (Get-Content -Path $stampFile -Raw -Encoding UTF8).Trim().ToLowerInvariant() } else { "" }
    if ($newHash -ne $oldHash) {
        Write-Host "[2/4] Installazione pacchetti PyQt6/httpx ($reqFile)..." -ForegroundColor Green
        Invoke-Checked -Exe $VenvPython -Args @("-m", "pip", "install", "-r", $reqFile) -FailureMessage "pip install Client fallito"
        Write-Utf8NoBom -Path $stampFile -Content $newHash
    } else {
        Write-Host "[2/4] Dipendenze Client gia' aggiornate." -ForegroundColor Gray
    }
}

# 3. Auto-rilevamento server_url e api_token senza dover passare parametri
$ClientCfgPath = Join-Path $ClientDir "config.json"
$resolvedServerUrl = if ($ServerHost) { Resolve-NormalizedServerUrl -RawHostOrUrl $ServerHost -DefaultPort $Port } else { "" }
$resolvedToken = if ($ApiToken) { $ApiToken.Trim() } else { "" }
$resolvedProfile = if ($ProfileName) { $ProfileName } else { "Server Principale" }
$resolvedHotel = $HotelName
$repoUrl = "git@github.com:PaoloTa-code/PaoloSoft_Client.git"

# Priorita' 1: file client_production_config.json copiato accanto al client o sul Desktop
if (-not $resolvedServerUrl -or -not $resolvedToken) {
    foreach ($dropCfg in @(
        (Join-Path $ClientDir "client_production_config.json"),
        (Join-Path $DesktopRoot "client_production_config.json")
    )) {
        $imp = Read-JsonUtf8Safe -Path $dropCfg
        if ($null -ne $imp -and $imp.server_url -and $imp.api_token) {
            if (-not $resolvedServerUrl) { $resolvedServerUrl = [string]$imp.server_url }
            if (-not $resolvedToken) { $resolvedToken = [string]$imp.api_token }
            if (-not $ProfileName -and $imp.profile_name) { $resolvedProfile = [string]$imp.profile_name }
            if (-not $resolvedHotel -and $imp.hotel_name) { $resolvedHotel = [string]$imp.hotel_name }
            Write-Host "[3/4] Rilevata configurazione automatica da '$dropCfg'." -ForegroundColor Green
            break
        }
    }
}

# Priorita' 2: eventuale server locale sullo stesso PC
$localSrvSuggestionUrl = ""
$localSrvSuggestionTok = ""
$parentDir = Split-Path -Parent $ClientDir
foreach ($srvCand in @(
    (Join-Path $parentDir "PaoloSoft_server\config.json"),
    (Join-Path $parentDir "PaoloSoft_server2\config.json"),
    (Join-Path $DesktopRoot "PaoloSoft_server\config.json"),
    (Join-Path $DesktopRoot "PaoloSoft_server2\config.json")
)) {
    $sc = Read-JsonUtf8Safe -Path $srvCand
    if ($null -ne $sc -and $sc.microservices -and $sc.microservices.api_token) {
        $tokCand = [string]$sc.microservices.api_token
        if ($tokCand -and $tokCand -notmatch "^(<.*>|INSERISCI_QUI.*)$") {
            $srvPortCand = if ($sc.microservices.server_port) { [int]$sc.microservices.server_port } else { $Port }
            $localSrvSuggestionUrl = "http://127.0.0.1:$srvPortCand"
            $localSrvSuggestionTok = $tokCand.Trim()
            if (-not $resolvedHotel -and $sc.hotel_name) { $resolvedHotel = [string]$sc.hotel_name }
            break
        }
    }
}

# Priorita' 3: config.json esistente e valido
$existingCfg = Read-JsonUtf8Safe -Path $ClientCfgPath
$hasValidExisting = $false
if ($null -ne $existingCfg -and $existingCfg.server_url -and $existingCfg.api_token) {
    $exTok = [string]$existingCfg.api_token
    if ($exTok -and $exTok -notmatch "^(<.*>|INSERISCI_QUI.*)$") {
        $hasValidExisting = $true
        if (-not $resolvedServerUrl) { $resolvedServerUrl = [string]$existingCfg.server_url }
        if (-not $resolvedToken) { $resolvedToken = $exTok.Trim() }
        if (-not $ProfileName -and $existingCfg.profile_name) { $resolvedProfile = [string]$existingCfg.profile_name }
        if (-not $resolvedHotel -and $existingCfg.hotel_name) { $resolvedHotel = [string]$existingCfg.hotel_name }
        if ($existingCfg.github_repo_url) { $repoUrl = [string]$existingCfg.github_repo_url }
    }
}

if ($hasValidExisting -and -not $ServerHost -and -not $ApiToken) {
    Write-Host "[3/4] Configurazione Client gia' presente: $resolvedServerUrl" -ForegroundColor Cyan
    $reconf = (Read-Host "Premi Invio per mantenerla e avviare, oppure digita N per cambiarla").Trim()
    if ($reconf -match "^(n|no)$") {
        $resolvedServerUrl = ""
        $resolvedToken = ""
    }
}

if (-not $resolvedServerUrl) {
    $defaultUrlHint = if ($localSrvSuggestionUrl) { $localSrvSuggestionUrl } else { "http://127.0.0.1:$Port" }
    $inHost = (Read-Host "Indirizzo IP o URL del Server (es. 192.168.1.50 | Invio per $defaultUrlHint)").Trim()
    $resolvedServerUrl = if ($inHost) {
        Resolve-NormalizedServerUrl -RawHostOrUrl $inHost -DefaultPort $Port
    } else {
        $defaultUrlHint
    }
}

if (-not $resolvedToken) {
    if ($localSrvSuggestionTok -and ($resolvedServerUrl -match "127\.0\.0\.1|localhost")) {
        $inTok = (Read-Host "API Token Server (Invio per usare automaticamente quello rilevato in locale)").Trim()
        $resolvedToken = if ($inTok) { $inTok } else { $localSrvSuggestionTok }
    } else {
        $resolvedToken = (Read-Host "API Token Server (visibile a fine Setup Server o in PaoloSoft_server\config.json)").Trim()
    }
}

if (-not $resolvedServerUrl) {
    throw "URL Server obbligatorio per configurare il Client."
}

$cfgObj = [ordered]@{
    profile_name = $resolvedProfile
    hotel_name = $resolvedHotel
    server_url = $resolvedServerUrl
    api_token = $resolvedToken
    ui_language = "it"
    auto_update = $true
    verify_tls = $true
    github_repo_url = $repoUrl
}
Write-Host "[3/4] Salvataggio config.json Client in $ClientCfgPath..." -ForegroundColor Green
Write-Utf8NoBom -Path $ClientCfgPath -Content (($cfgObj | ConvertTo-Json -Depth 4) + "`n")

# Verifica connettivita' verso Server
Write-Host "[4/4] Verifica connessione a $resolvedServerUrl/health..." -ForegroundColor Green
try {
    $resp = Invoke-WebRequest -Uri "$($resolvedServerUrl.TrimEnd('/'))/health" -UseBasicParsing -TimeoutSec 5
    if ($resp.StatusCode -eq 200) {
        Write-Host "      [OK] Server raggiungibile." -ForegroundColor Green
    } else {
        Write-Warning "Server ha risposto HTTP $($resp.StatusCode)."
    }
} catch {
    Write-Warning "Server non ancora raggiungibile ($($_.Exception.Message)). Verifica IP, porta e firewall."
}

if (-not $SkipShortcut) {
    try {
        $shortcutPath = Join-Path $DesktopRoot "PaoloSoft Client.lnk"
        $wsh = New-Object -ComObject WScript.Shell
        $sc = $wsh.CreateShortcut($shortcutPath)
        $sc.TargetPath = Join-Path $ClientDir "Avvia-Client.bat"
        $sc.WorkingDirectory = $ClientDir
        $sc.Description = "PaoloSoft Thin Client — $resolvedProfile ($resolvedServerUrl)"
        $icoPath = Join-Path $ClientDir "assets\icon.ico"
        if (Test-Path $icoPath) {
            $sc.IconLocation = "$icoPath,0"
        }
        $sc.Save()
        Write-Host "      [OK] Collegamento Desktop pronto: $shortcutPath" -ForegroundColor Green
    } catch {
        Write-Warning "Impossibile creare collegamento Desktop: $($_.Exception.Message)"
    }
}

if (-not $SkipLaunch -and (Test-Path $VenvPythonW) -and (Test-Path (Join-Path $ClientDir "main.py"))) {
    $env:PAOLOSOFT_FORCE_HTTP_CLIENT = "1"
    $env:PAOLOSOFT_CLIENT_DATA_DIR = $ClientDir
    $env:PAOLOSOFT_CLIENT_CONFIG_PATH = $ClientCfgPath
    Start-Process -FilePath $VenvPythonW -ArgumentList @("`"$ClientDir\main.py`"") -WorkingDirectory $ClientDir | Out-Null
    Write-Host "      [OK] PaoloSoft Client avviato." -ForegroundColor Green
}
