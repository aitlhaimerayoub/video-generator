# GeoGlobeTales Video Factory - one-time setup for Windows 10/11
# Installs only free, local tools. No API keys, no subscriptions, nothing uploaded.
# Run by double-clicking setup.bat in the repository root (it calls this script with the right options).
param(
    [switch]$WithBlender,      # also install Blender (optional, ~400 MB) via winget
    [switch]$SkipVoices,
    [switch]$SkipMapData
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # makes Invoke-WebRequest much faster
# This script lives in scripts\windows\; the repository root is two levels up.
$Root = (Resolve-Path (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "..\..")).Path
Set-Location $Root
New-Item -ItemType Directory -Force -Path "$Root\logs", "$Root\tools", "$Root\data\ne", "$Root\data\voices", "$Root\output" | Out-Null
$Log = "$Root\logs\setup_log.txt"
Start-Transcript -Path $Log -Force | Out-Null

function Say($msg, $color = "Cyan") { Write-Host "`n==> $msg" -ForegroundColor $color }
function Download($url, $dest) {
    if ((Test-Path $dest) -and ((Get-Item $dest).Length -gt 1000)) { Write-Host "   already have $(Split-Path -Leaf $dest)"; return }
    Write-Host "   downloading $(Split-Path -Leaf $dest) ..."
    $tmp = "$dest.part"
    & curl.exe -L --fail --retry 3 -s -S -o "$tmp" "$url"
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $url" }
    Move-Item -Force "$tmp" "$dest"
}

Write-Host "GeoGlobeTales Video Factory - setup" -ForegroundColor Yellow
Write-Host "Folder: $Root"

# ---------------------------------------------------------------- 1. Python
Say "Checking Python 3.10+"
function Find-Python {
    $cands = @()
    foreach ($v in @("3.12", "3.13", "3.11", "3.10")) {
        try { $p = & py "-$v" -c "import sys;print(sys.executable)" 2>$null; if ($LASTEXITCODE -eq 0 -and $p) { $cands += $p.Trim() } } catch {}
    }
    foreach ($d in @("$env:LOCALAPPDATA\Programs\Python\Python312", "$env:LOCALAPPDATA\Programs\Python\Python313", "$env:LOCALAPPDATA\Programs\Python\Python311", "C:\Program Files\Python312", "C:\Program Files\Python313", "C:\Program Files\Python311")) {
        if (Test-Path "$d\python.exe") { $cands += "$d\python.exe" }
    }
    try { $p = & python -c "import sys;assert sys.version_info>=(3,10);print(sys.executable)" 2>$null; if ($LASTEXITCODE -eq 0 -and $p -and ($p -notmatch "WindowsApps")) { $cands += $p.Trim() } } catch {}
    return ($cands | Select-Object -First 1)
}
$Py = Find-Python
if (-not $Py) {
    Say "Python not found - installing Python 3.12 with winget (free, from python.org)" "Yellow"
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    $Py = Find-Python
}
if (-not $Py) { throw "Python could not be installed automatically. Install Python 3.12 from https://www.python.org/downloads/ (tick 'Add to PATH') and run setup again." }
Write-Host "   using $Py"

# ---------------------------------------------------------------- 2. Virtual environment + packages
Say "Creating private Python environment (.venv) and installing packages"
if (-not (Test-Path "$Root\.venv\Scripts\python.exe")) { & $Py -m venv "$Root\.venv" }
$VPy = "$Root\.venv\Scripts\python.exe"
& $VPy -m pip install --upgrade pip --quiet
& $VPy -m pip install -r "$Root\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw "pip install failed - see $Log" }

# Make the ggt package (src\ggt) importable from this environment, e.g. ".venv\Scripts\python.exe -m ggt.voices".
# A .pth file only adds a folder to sys.path; nothing is downloaded or installed.
$Site = (& $VPy -c "import sysconfig; print(sysconfig.get_paths()['purelib'])").Trim()
Set-Content -Path (Join-Path $Site "video_generator_src.pth") -Value "$Root\src" -Encoding ASCII

Say "Installing Piper TTS (local neural voice engine)"
& $VPy -m pip install piper-tts
if ($LASTEXITCODE -ne 0) {
    Write-Host "   pip piper-tts failed, using the standalone piper.exe instead" -ForegroundColor Yellow
    Download "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip" "$Root\tools\piper_windows_amd64.zip"
    Expand-Archive -Force "$Root\tools\piper_windows_amd64.zip" "$Root\tools"
}

# ---------------------------------------------------------------- 3. FFmpeg
Say "Checking FFmpeg"
$ff = Get-ChildItem -Path "$Root\tools\ffmpeg" -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue | Select-Object -First 1
$sysff = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ff -and -not $sysff) {
    Download "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" "$Root\tools\ffmpeg.zip"
    Expand-Archive -Force "$Root\tools\ffmpeg.zip" "$Root\tools\ffmpeg"
    Remove-Item "$Root\tools\ffmpeg.zip"
} else { Write-Host "   FFmpeg found" }

# ---------------------------------------------------------------- 4. Voices (public-domain Piper voices only)
if (-not $SkipVoices) {
    Say "Downloading narrator voices (public-domain Piper voices, safe for monetized videos)"
    $hf = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en"
    foreach ($v in @(@("en_US", "norman", "medium"), @("en_US", "john", "medium"), @("en_GB", "cori", "high"))) {
        $name = "$($v[0])-$($v[1])-$($v[2])"
        $base = "$hf/$($v[0])/$($v[1])/$($v[2])"
        Download "$base/$name.onnx" "$Root\data\voices\$name.onnx"
        Download "$base/$name.onnx.json" "$Root\data\voices\$name.onnx.json"
        Download "$base/MODEL_CARD" "$Root\data\voices\$name.MODEL_CARD.txt"
    }
}

# ---------------------------------------------------------------- 5. Natural Earth map data (public domain)
if (-not $SkipMapData) {
    Say "Downloading Natural Earth map data (public domain)"
    $ne = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson"
    foreach ($f in @("ne_110m_admin_0_countries", "ne_50m_admin_0_countries", "ne_10m_admin_0_countries",
                     "ne_50m_populated_places_simple", "ne_10m_populated_places_simple",
                     "ne_50m_rivers_lake_centerlines", "ne_50m_lakes", "ne_50m_geography_regions_polys",
                     "ne_50m_admin_1_states_provinces", "ne_110m_graticules_10")) {
        Download "$ne/$f.geojson" "$Root\data\ne\$f.geojson"
    }
}

# ---------------------------------------------------------------- 6. Optional Blender
if ($WithBlender) {
    Say "Installing Blender (optional 3D globe renderer)"
    winget install -e --id BlenderFoundation.Blender --accept-package-agreements --accept-source-agreements
}

# ---------------------------------------------------------------- 7. Shortcut + health check
Say "Creating desktop shortcut"
try {
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\GeoGlobeTales Video Factory.lnk")
    $lnk.TargetPath = "$Root\.venv\Scripts\pythonw.exe"
    $lnk.Arguments = "`"$Root\scripts\app_gui.py`""
    $lnk.WorkingDirectory = $Root
    $lnk.IconLocation = "$Root\assets\app.ico"
    $lnk.Save()
} catch { Write-Host "   (could not create shortcut: $_)" }

Say "Running the dependency check"
& $VPy "$Root\scripts\doctor.py"

Say "Setup finished. Start the app with the desktop shortcut or run_app.bat" "Green"
Stop-Transcript | Out-Null
