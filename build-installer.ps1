$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not (Test-Path 'dist\Arkadia-Telegram-App.exe' -PathType Leaf)) {
    throw 'Build the standalone executable first with .\build.ps1.'
}
$VersionMatch = [regex]::Match((Get-Content app.py -Raw), '(?m)^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"')
if (-not $VersionMatch.Success) { throw 'Cannot determine application version.' }
$Version = $VersionMatch.Groups[1].Value

$Compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($Compiler) {
    $ISCC = $Compiler.Source
} else {
    $Candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    $ISCC = $Candidates | Where-Object { Test-Path $_ -PathType Leaf } | Select-Object -First 1
}
if (-not $ISCC) {
    throw 'Install Inno Setup 6 (6.3 or later) from https://jrsoftware.org/isinfo.php, then run .\build-installer.ps1.'
}
& $ISCC "/DAppVersion=$Version" "$PSScriptRoot\installer.iss"
if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed.' }
if (-not (Test-Path 'dist\Arkadia-Telegram-App-Setup.exe' -PathType Leaf)) {
    throw 'Installer executable not found.'
}
Write-Host "Built: $PSScriptRoot\dist\Arkadia-Telegram-App-Setup.exe" -ForegroundColor Green
Get-FileHash 'dist\Arkadia-Telegram-App-Setup.exe' -Algorithm SHA256
