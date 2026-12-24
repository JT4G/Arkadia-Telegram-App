param([switch]$Installer)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw 'Install Python 3.12 for Windows first, including the Python launcher.'
}
& py -3.12 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required to build the executable.' }
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $Python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Build dependency installation failed.' }
& $Python -c "import struct; assert struct.calcsize('P') == 8, '64-bit Python required'"
if ($LASTEXITCODE -ne 0) { throw '64-bit Python 3.12 is required.' }
& $Python -m unittest -v
if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
& $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name Arkadia-Telegram-App app.py
if ($LASTEXITCODE -ne 0) { throw 'Executable build failed.' }
Write-Host "Built: $PSScriptRoot\dist\Arkadia-Telegram-App.exe" -ForegroundColor Green

Get-FileHash "dist\Arkadia-Telegram-App.exe" -Algorithm SHA256
if ($Installer) { & "$PSScriptRoot\build-installer.ps1" }
