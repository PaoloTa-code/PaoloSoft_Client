<#
.SYNOPSIS
    PaoloSoft Client — Installazione Parallela Git su Postazione Operatore (Affiancata a Produzione 'master').

.DESCRIPTION
    Clona o aggiorna la nuova architettura Thin Client (`PaoloSoft_client`) in una cartella separata
    senza toccare la produzione esistente (`Desktop\PaoloSoft2`):
      1. Clona/aggiorna il branch Git indicato (default: 'main') in `Desktop\PaoloSoft_client`.
      2. Crea un virtualenv leggero con `requirements-client.txt` (solo PyQt6 + httpx, zero Firebird/Playwright).
      3. Scrive `Desktop\PaoloSoft_client\config.json` puntato al Server parallelo (`http://<ServerHost>:<Port>`)
         con `profile_name` ben visibile nel titolo finestra.
      4. Crea un collegamento Desktop distinto (`PaoloSoft Client (Parallelo 27500).lnk`).

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\Setup-Parallel-Client.ps1 -ServerHost 192.168.10.85 -Port 27500 -ApiToken "<TOKEN>" -Branch main
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ServerHost,
    [int]$Port = 27500,
    [Parameter(Mandatory = $true)][string]$ApiToken,
    [string]$RepoUrl = "git@github.com:PaoloTa-code/PaoloSoft_Client.git",
    [string]$Branch = "main",
    [string]$ClientDir = "",
    [string]$ProfileName = "",
    [string]$HotelName = "",
    [switch]$SkipShortcut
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

function Write-Utf8NoBom {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Content
    )
    $absPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($absPath, $Content, $utf8NoBom)
}

$DesktopRoot = if (Test-Path (Join-Path $env:USERPROFILE "Desktop")) {
    Join-Path $env:USERPROFILE "Desktop"
} else {
    [Environment]::GetFolderPath("Desktop")
}

if (-not $ClientDir) {
    $scriptRepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    if ((Test-Path (Join-Path $scriptRepoRoot "ui\shell\bootstrap.py")) -and -not (Test-Path (Join-Path $scriptRepoRoot "microservices\server\app.py"))) {
        $ClientDir = $scriptRepoRoot
    } else {
        $ClientDir = Join-Path $DesktopRoot "PaoloSoft_client"
    }
}
if (-not $ProfileName) {
    $ProfileName = if ($Port -ne 27400) { "STAGING (Parallelo :$Port)" } else { "Server Principale" }
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git non trovato nel PATH. Installa Git for Windows e riprova."
}

# 1. Verifica raggiungibilita' del Server parallelo
$ServerUrl = "http://$($ServerHost.Trim()):$Port"
Write-Host "[1/4] Verifica connettivita' Server parallelo ($ServerUrl/health)..." -ForegroundColor Green
try {
    $resp = Invoke-WebRequest -Uri "$ServerUrl/health" -UseBasicParsing -TimeoutSec 5
    if ($resp.StatusCode -ne 200) {
        Write-Warning "Server $ServerUrl ha risposto HTTP $($resp.StatusCode)."
    } else {
        Write-Host "      [OK] Server raggiungibile." -ForegroundColor Green
    }
} catch {
    Write-Warning "Server $ServerUrl non ancora raggiungibile ($($_.Exception.Message)). Continuo comunque con l'installazione Client."
}

# 2. Clone o aggiornamento Git nella cartella isolata ClientDir
New-Item -ItemType Directory -Force -Path $ClientDir | Out-Null
if (-not (Test-Path (Join-Path $ClientDir ".git"))) {
    Write-Host "[2/4] Clone GitHub ($RepoUrl @ $Branch) in $ClientDir..." -ForegroundColor Green
    Invoke-Checked -Exe "git" -Args @("clone", "--branch", $Branch, $RepoUrl, $ClientDir) -FailureMessage "git clone Client fallito"
} else {
    Write-Host "[2/4] Aggiornamento Git Client in $ClientDir (origin/$Branch)..." -ForegroundColor Green
    & git -C $ClientDir config remote.origin.fetch "+refs/heads/*:refs/remotes/origin/*" 2>$null | Out-Null
    Invoke-Checked -Exe "git" -Args @("-C", $ClientDir, "fetch", "--prune", "origin", "+refs/heads/${Branch}:refs/remotes/origin/${Branch}") -FailureMessage "git fetch Client fallito"
    Invoke-Checked -Exe "git" -Args @("-C", $ClientDir, "checkout", "-B", $Branch, "origin/$Branch") -FailureMessage "git checkout Client fallito"
    Invoke-Checked -Exe "git" -Args @("-C", $ClientDir, "reset", "--hard", "origin/$Branch") -FailureMessage "git reset Client fallito"
}

foreach ($batName in @("Avvia-Client.bat", "Aggiorna-Client.bat", "Configura-Client.bat")) {
    $srcBat = Join-Path $ClientDir "deploy\client\$batName"
    $dstBat = Join-Path $ClientDir $batName
    if (Test-Path $srcBat) {
        Copy-Item -Path $srcBat -Destination $dstBat -Force
    }
}

# 3. Ambiente virtualenv leggero (solo Thin Client PyQt6/httpx)
$VenvDir = Join-Path $ClientDir "venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[3/4] Creazione virtualenv Thin Client in $VenvDir..." -ForegroundColor Green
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
        Write-Host "[3/4] Installazione pacchetti Thin Client ($reqFile)..." -ForegroundColor Green
        Invoke-Checked -Exe $VenvPython -Args @("-m", "pip", "install", "-r", $reqFile) -FailureMessage "pip install Client fallito"
        Write-Utf8NoBom -Path $stampFile -Content $newHash
    }
}

# 4. Scrittura config.json Client locale isolato (UTF-8 senza BOM) + collegamento Desktop
$ClientCfgPath = Join-Path $ClientDir "config.json"
$cfgObj = [ordered]@{
    profile_name = $ProfileName
    hotel_name = $HotelName
    server_url = $ServerUrl
    api_token = $ApiToken.Trim()
    ui_language = "it"
    auto_update = $true
    verify_tls = $true
    github_repo_url = $RepoUrl
}
Write-Host "[4/4] Scrittura configurazione Client in $ClientCfgPath..." -ForegroundColor Green
Write-Utf8NoBom -Path $ClientCfgPath -Content (($cfgObj | ConvertTo-Json -Depth 4) + "`n")

if (-not $SkipShortcut) {
    try {
        $shortcutName = if ($Port -ne 27400) { "PaoloSoft Client (Parallelo $Port).lnk" } else { "PaoloSoft Client.lnk" }
        $shortcutPath = Join-Path $DesktopRoot $shortcutName
        $wsh = New-Object -ComObject WScript.Shell
        $sc = $wsh.CreateShortcut($shortcutPath)
        $sc.TargetPath = Join-Path $ClientDir "Avvia-Client.bat"
        $sc.WorkingDirectory = $ClientDir
        $sc.Description = "PaoloSoft Thin Client — $ProfileName ($ServerUrl)"
        $icoPath = Join-Path $ClientDir "assets\icon.ico"
        if (Test-Path $icoPath) {
            $sc.IconLocation = "$icoPath,0"
        }
        $sc.Save()
        Write-Host "      [OK] Collegamento Desktop creato: $shortcutPath" -ForegroundColor Green
    } catch {
        Write-Warning "Impossibile creare il collegamento Desktop: $($_.Exception.Message)"
    }
}

Write-Host ""
Write-Host "============================================================================" -ForegroundColor Green
Write-Host " PAOLOSOFT CLIENT PARALLELO PRONTO!" -ForegroundColor Green
Write-Host " Cartella       : $ClientDir" -ForegroundColor Cyan
Write-Host " Server Target  : $ServerUrl" -ForegroundColor Cyan
Write-Host " Profilo UI     : $ProfileName" -ForegroundColor Yellow
Write-Host " Avvio          : doppio clic su '$ClientDir\Avvia-Client.bat'" -ForegroundColor White
Write-Host " Aggiornamento  : doppio clic su '$ClientDir\Aggiorna-Client.bat'" -ForegroundColor White
Write-Host "============================================================================" -ForegroundColor Green
