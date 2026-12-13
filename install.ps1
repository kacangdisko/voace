# Voace installer for Windows. Run in PowerShell:
#   irm https://raw.githubusercontent.com/kacangdisko/voace/main/install.ps1 | iex
# Installs into %USERPROFILE%\Voace ($env:VOACE_DIR to change). Run it again to update: models\ and data\ are kept.
$ErrorActionPreference = "Stop"
$Repo = "kacangdisko/voace"
$Dir = if ($env:VOACE_DIR) { $env:VOACE_DIR } else { Join-Path $HOME "Voace" }
$Zip = if ($env:VOACE_ZIP) { $env:VOACE_ZIP } else { "https://github.com/$Repo/releases/latest/download/voace.zip" }

function Check($step) { if ($LASTEXITCODE -ne 0) { throw "$step failed (exit code $LASTEXITCODE)" } }

Write-Host "==> Installing Voace into $Dir"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$tmp = Join-Path $env:TEMP "voace.zip"
if (Test-Path $Zip) { Copy-Item $Zip $tmp -Force } else { $ProgressPreference = "SilentlyContinue"; Invoke-WebRequest $Zip -OutFile $tmp }
Expand-Archive $tmp -DestinationPath $Dir -Force
Remove-Item $tmp
Set-Location $Dir

Write-Host "==> Python 3.12 and packages (via uv)"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"; Check "Installing uv"
    $env:Path = "$HOME\.local\bin;$env:Path"
}
if (-not (Test-Path .venv\Scripts\python.exe)) { uv venv --python 3.12 .venv; Check "Creating the Python environment" }
uv pip install --python .venv\Scripts\python.exe -r requirements.txt; Check "Installing packages"

Write-Host "==> Speech models (about 1 GB the first time)"
.venv\Scripts\python.exe scripts\download_models.py --whisper; Check "Downloading models"

$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Voace.lnk"))
$shortcut.TargetPath = Join-Path $Dir "start.bat"
$shortcut.WorkingDirectory = $Dir
$shortcut.Save()

Write-Host ""
Write-Host "Voace is installed. To start it, double-click Voace on your Desktop."
Write-Host "It opens http://localhost:8000 in your browser (use Chrome or Edge, not Firefox)."
Write-Host "PowerPoint slides need LibreOffice (libreoffice.org); PDF slides work without it."
