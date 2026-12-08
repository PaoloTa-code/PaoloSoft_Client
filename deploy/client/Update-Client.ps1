<#
.SYNOPSIS
    PaoloSoft Client — Aggiornamento automatico da GitHub e verifica dipendenze leggere.

.DESCRIPTION
    Esegue sul Client (sorgenti Python puri senza diritti amministrativi):
      1. Verifica pulizia worktree in %LOCALAPPDATA%\PaoloSoft\Client.
      2. Esegue git fetch origin <Branch> e pull --ff-only se presenti nuovi commit.
      3. Esegue `pip install -r requirements.txt` solo se cambia l'hash SHA256.
      4. Opzionalmente avvia il Client PyQt6 con Splash Screen (`-LaunchAfter`).
#>

[CmdletBinding()]
param(
    [string]$Branch = "",
    [string]$AppDir = "",
    [string]$DataDir = "",
    [switch]$SkipPull,
    [switch]$LaunchAfter
)

$ErrorActionPreference = "Stop"

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
}

if (-not $AppDir -or -not $AppDir.Trim()) {
    $AppDir = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}
if (-not $DataDir -or -not $DataDir.Trim()) {
    $DataDir = $AppDir
}
if (-not $Branch -or -not $Branch.Trim()) {
    try {
        $detected = (& git -c safe.directory=* -C $AppDir rev-parse --abbrev-ref HEAD 2>$null | Out-String).Trim()
        if ($detected -and $detected -ne "HEAD") { $Branch = $detected } else { $Branch = "main" }
    } catch {
        $Branch = "main"
    }
}

$LogsDir = Join-Path $DataDir "logs"
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
$LogFile = Join-Path $LogsDir "update_client.log"

function Write-ClientLog {
    param([string]$Message, [string]$Level = "INFO")
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "[$ts] [$Level] $Message"
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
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

function Sync-RootClientLaunchers {
    param([string]$CodeRoot)
    foreach ($batName in @("Avvia-Client.bat", "Aggiorna-Client.bat", "Configura-Client.bat")) {
        $srcBat = Join-Path $CodeRoot "deploy\client\$batName"
        $dstBat = Join-Path $CodeRoot $batName
        $hasRootBatch = (Test-Path (Join-Path $CodeRoot "Avvia-Client.bat")) -or (Test-Path $dstBat)
        if ((Test-Path $srcBat) -and $hasRootBatch) {
            $needsCopy = (-not (Test-Path $dstBat)) -or ((Get-FileHash -Path $srcBat -Algorithm SHA256).Hash -ne (Get-FileHash -Path $dstBat -Algorithm SHA256).Hash)
            if ($needsCopy) {
                Copy-Item -Path $srcBat -Destination $dstBat -Force
                Write-ClientLog "Aggiornato launcher root '$batName' da deploy\client."
            }
        }
    }
}

function Sync-DesktopShortcutIcons {
    param([string]$CodeRoot)
    $icoPath = Join-Path $CodeRoot "assets\icon.ico"
    if (-not (Test-Path $icoPath)) {
        return
    }
    $desktopRoot = if (Test-Path (Join-Path $env:USERPROFILE "Desktop")) {
        Join-Path $env:USERPROFILE "Desktop"
    } else {
        [Environment]::GetFolderPath("Desktop")
    }
    if (-not $desktopRoot -or -not (Test-Path $desktopRoot)) {
        return
    }
    try {
        $wsh = New-Object -ComObject WScript.Shell
        $normRoot = [System.IO.Path]::GetFullPath($CodeRoot).TrimEnd('\').ToLowerInvariant()
        $desiredLoc = "$icoPath,0"
        Get-ChildItem -Path $desktopRoot -Filter "PaoloSoft Client*.lnk" -File -ErrorAction SilentlyContinue | ForEach-Object {
            $sc = $wsh.CreateShortcut($_.FullName)
            $target = if ($sc.TargetPath) { $sc.TargetPath.ToLowerInvariant() } else { "" }
            $workDir = if ($sc.WorkingDirectory) { $sc.WorkingDirectory.TrimEnd('\').ToLowerInvariant() } else { "" }
            if (($target -like "$normRoot*") -or ($workDir -eq $normRoot)) {
                if ($sc.IconLocation -ne $desiredLoc) {
                    $sc.IconLocation = $desiredLoc
                    $sc.Save()
                    Write-ClientLog "Aggiornata icona collegamento Desktop '$($_.Name)'."
                }
            }
        }
    } catch {
        Write-ClientLog "Avviso aggiornamento icona collegamenti Desktop: $($_.Exception.Message)" "WARN"
    }
}

$env:PAOLOSOFT_CLIENT_DATA_DIR = $DataDir
$env:PAOLOSOFT_FORCE_HTTP_CLIENT = "1"
$localClientCfg = Join-Path $AppDir "config.json"
if (Test-Path $localClientCfg) {
    $env:PAOLOSOFT_CLIENT_CONFIG_PATH = $localClientCfg
}

$VenvPython = Join-Path $AppDir "venv\Scripts\python.exe"
$VenvPythonW = Join-Path $AppDir "venv\Scripts\pythonw.exe"
$MainPy = Join-Path $AppDir "main.py"

if (-not (Test-Path $VenvPython)) {
    Write-ClientLog "Virtualenv Client assente; creazione automatica in '$AppDir\venv'..."
    $basePy = $null
    foreach ($probe in @(
        @{ Exe = "py"; Args = @("-3", "-c", "import sys; print(sys.executable)") },
        @{ Exe = "python"; Args = @("-c", "import sys; print(sys.executable)") }
    )) {
        if (Get-Command $probe.Exe -ErrorAction SilentlyContinue) {
            $out = (& $probe.Exe @($probe.Args) 2>$null | Select-Object -Last 1)
            if ($LASTEXITCODE -eq 0 -and $out) {
                $cand = $out.ToString().Trim()
                if ($cand -and (Test-Path $cand) -and ($cand -notmatch "WindowsApps\\python")) {
                    $basePy = $cand
                    break
                }
            }
        }
    }
    if (-not $basePy) {
        throw "Python 3.12+ non trovato nel PATH. Installa Python x64 e riprova."
    }
    & $basePy -m venv (Join-Path $AppDir "venv")
    if ($LASTEXITCODE -ne 0) {
        throw "Creazione virtualenv Client fallita."
    }
    & $VenvPython -m pip install --upgrade pip --quiet 2>$null | Out-Null
}

function Invoke-GitCapture {
    param([Parameter(Mandatory = $true)][string[]]$Args)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $gitArgs = @("-c", "safe.directory=*") + $Args
        $out = & git @gitArgs 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return @{ Code = $code; Output = (($out | Out-String).Trim()) }
}

if (-not $SkipPull -and (Test-Path (Join-Path $AppDir ".git")) -and (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-ClientLog "Controllo aggiornamenti GitHub ($Branch)..."
    [void](Invoke-GitCapture -Args @("-C", $AppDir, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"))
    $fetchRes = Invoke-GitCapture -Args @("-C", $AppDir, "fetch", "--prune", "origin", "+refs/heads/${Branch}:refs/remotes/origin/${Branch}")
    if ($fetchRes.Code -ne 0) {
        Write-ClientLog "Errore git fetch da origin/$Branch`: $($fetchRes.Output)" "ERROR"
        throw "Aggiornamento Client fallito (git fetch): $($fetchRes.Output)"
    }
    $localSha = (Invoke-GitCapture -Args @("-C", $AppDir, "rev-parse", "HEAD")).Output
    $remoteSha = (Invoke-GitCapture -Args @("-C", $AppDir, "rev-parse", "origin/$Branch")).Output
    $dirty = (Invoke-GitCapture -Args @("-C", $AppDir, "status", "--porcelain", "--untracked-files=no")).Output
    if ($remoteSha -and ($localSha -ne $remoteSha -or $dirty)) {
        Write-ClientLog "Aggiornamento Client al commit $($remoteSha.Substring(0, 7)) (config.json e venv preservati)..."
        if (-not $dirty) {
            [void](Invoke-GitCapture -Args @("-C", $AppDir, "checkout", "-B", $Branch, "--track", "origin/$Branch"))
            $pullRes = Invoke-GitCapture -Args @("-C", $AppDir, "pull", "--ff-only", "origin", $Branch)
            if ($pullRes.Code -ne 0) {
                Write-ClientLog "Fast-forward non applicabile; riallineamento pulito su origin/$Branch..." "WARN"
                $rstRes = Invoke-GitCapture -Args @("-C", $AppDir, "reset", "--hard", "origin/$Branch")
                if ($rstRes.Code -ne 0) {
                    throw "git reset --hard origin/$Branch fallito sul Client: $($rstRes.Output)"
                }
            }
        } else {
            Write-ClientLog "File tracciati modificati/CRLF rilevati; riallineamento pulito su origin/$Branch (config.json preservato)..." "WARN"
            [void](Invoke-GitCapture -Args @("-C", $AppDir, "checkout", "-B", $Branch, "--track", "origin/$Branch"))
            $rstRes = Invoke-GitCapture -Args @("-C", $AppDir, "reset", "--hard", "origin/$Branch")
            if ($rstRes.Code -ne 0) {
                throw "git reset --hard origin/$Branch fallito sul Client: $($rstRes.Output)"
            }
        }
    } else {
        Write-ClientLog "PaoloSoft Client e gia aggiornato ($($localSha.Substring(0, 7)))."
    }
} elseif (-not $SkipPull -and -not (Test-Path (Join-Path $AppDir ".git"))) {
    Write-ClientLog "Cartella '$AppDir' non e' un repository Git (.git assente): impossibile aggiornare da GitHub." "ERROR"
    throw "Repository Git (.git) mancante in '$AppDir'. Clona PaoloSoft_Client da GitHub."
}

Sync-RootClientLaunchers -CodeRoot $AppDir
Sync-DesktopShortcutIcons -CodeRoot $AppDir

$ReqPath = Join-Path $AppDir "requirements-client.txt"
if (-not (Test-Path $ReqPath)) {
    $ReqPath = Join-Path $AppDir "requirements.txt"
}
if (Test-Path $ReqPath) {
    $newHash = (Get-FileHash -Path $ReqPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $stampFile = Join-Path $DataDir ".deps_hash"
    $oldHash = if (Test-Path $stampFile) { (Get-Content -Path $stampFile -Raw -Encoding UTF8).Trim().ToLowerInvariant() } else { "" }
    if ($newHash -ne $oldHash) {
        Write-ClientLog "Aggiornamento pacchetti PyQt6/httpx da requirements.txt..."
        & $VenvPython -m pip install -q -r $ReqPath
        if ($LASTEXITCODE -ne 0) {
            throw "pip install Client fallito."
        }
        Write-Utf8NoBom -Path $stampFile -Content $newHash
    }
}

if ($LaunchAfter -and (Test-Path $VenvPythonW) -and (Test-Path $MainPy)) {
    Start-Process -FilePath $VenvPythonW -ArgumentList @("`"$MainPy`"") -WorkingDirectory $AppDir -PassThru | Out-Null
}
