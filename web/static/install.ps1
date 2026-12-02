# Sakha one-click installer for Windows 10 / 11
#   powershell -c "irm <site>/install.ps1 | iex"
# It is plain, readable PowerShell - nothing hidden, nothing uploaded.
# Everything lands in %LOCALAPPDATA%\Sakha and can be removed by deleting that folder.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$RepoZip  = if ($env:SAKHA_ZIP_URL) { $env:SAKHA_ZIP_URL } else { "https://github.com/atnight646-droid/pc-agent-free/archive/refs/heads/main.zip" }
$Target   = Join-Path $env:LOCALAPPDATA "Sakha"
$Work     = Join-Path $env:TEMP ("sakha-install-" + [guid]::NewGuid().ToString("N").Substring(0, 8))

function Say($text, $color = "Cyan") { Write-Host $text -ForegroundColor $color }
function Fail($text) { Write-Host $text -ForegroundColor Red; exit 1 }

Say ""
Say "  ============================================" White
Say "    Sakha - one-click install" White
Say "  ============================================" White
Say ""

# ---- 1. Python -----------------------------------------------------------
Say "[1/5] Python khujchi..." 
$python = $null
foreach ($candidate in @("python", "python3", "py")) {
    try {
        $version = & $candidate --version 2>&1
        if ($version -match "Python (\d+)\.(\d+)") {
            $major = [int]$Matches[1]; $minor = [int]$Matches[2]
            if ($major -eq 3 -and $minor -ge 10) { $python = $candidate; break }
        }
    } catch { }
}
if (-not $python) {
    Say "Python 3.10+ pai ni. Microsoft Store khulche - 'Python 3.12' install koro, tarpor ei command ta abar chalao." Yellow
    Start-Process "ms-windows-store://search/?query=Python%203.12"
    exit 1
}
Say "      ok: $python ($version)"

# ---- 2. download ---------------------------------------------------------
Say "[2/5] Sakha download hocche..."
New-Item -ItemType Directory -Force -Path $Work | Out-Null
$zip = Join-Path $Work "sakha.zip"
try {
    Invoke-WebRequest -Uri $RepoZip -OutFile $zip -UseBasicParsing
} catch {
    Fail "Download fail holo: $($_.Exception.Message)"
}
Expand-Archive -Path $zip -DestinationPath $Work -Force
$source = Get-ChildItem -Path $Work -Directory | Where-Object { Test-Path (Join-Path $_.FullName "pyproject.toml") } | Select-Object -First 1
if (-not $source) { Fail "Zip er moddhe project pai ni." }
Say "      ok: $($source.Name)"

# ---- 3. copy to %LOCALAPPDATA%\Sakha -------------------------------------
Say "[3/5] File gulo $Target e bosachchi..."
if (Test-Path $Target) {
    $backup = "$Target-old-" + (Get-Date -Format "yyyyMMdd-HHmmss")
    Rename-Item -Path $Target -NewName (Split-Path $backup -Leaf)
    Say "      purono copy ta rakha holo: $backup" DarkGray
}
New-Item -ItemType Directory -Force -Path $Target | Out-Null
Copy-Item -Path (Join-Path $source.FullName "*") -Destination $Target -Recurse -Force
Say "      ok"

# ---- 4. python packages --------------------------------------------------
Say "[4/5] Python packages install hocche (2-4 minute lagte pare)..."
Push-Location $Target
try {
    & $python -m pip install --upgrade pip --quiet
    & $python -m pip install --quiet .
    if ($LASTEXITCODE -ne 0) { throw "pip install fail holo" }
    Say "      ok: sakha install hoye geche"
    Say "      Playwright Chromium download hocche (~150 MB)..."
    & $python -m playwright install chromium
} catch {
    Say "      warn: $_" Yellow
} finally {
    Pop-Location
}

# ---- 5. shortcuts + start -------------------------------------------------
Say "[5/5] Shortcut banachchi..."
$launcher = Join-Path $Target "Sakha.bat"
@"
@echo off
title Sakha
cd /d "$Target"
"$python" -m sakha
if errorlevel 1 pause
"@ | Set-Content -Path $launcher -Encoding ASCII

$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath("Desktop"),
                   (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"))) {
    try {
        $shortcut = $shell.CreateShortcut((Join-Path $dir "Sakha.lnk"))
        $shortcut.TargetPath = $launcher
        $shortcut.WorkingDirectory = $Target
        $shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,14"
        $shortcut.Description = "Sakha - your PC companion"
        $shortcut.Save()
    } catch { }
}
Say "      ok: desktop + start menu shortcut"

Remove-Item -Path $Work -Recurse -Force -ErrorAction SilentlyContinue

Say ""
Say "  Done. Sakha cholche..." Green
Say "  Prothom bar Settings khulbe - sekhane nijer free Gemini key dao" White
Say "  (aistudio.google.com/apikey), ba Ollama diye offline chalao." White
Say ""
Start-Process -FilePath $launcher
