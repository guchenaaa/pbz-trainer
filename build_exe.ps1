param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root

& $Python -m PyInstaller --noconfirm --clean --onedir --windowed `
    --name "影之刃零修改器" `
    --icon "assets\app.ico" `
    --distpath release `
    --workpath build_onedir `
    --add-data "data;data" `
    --add-data "assets\app.ico;assets" `
    manager.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}

Write-Host "Built: $root\release\影之刃零修改器\影之刃零修改器.exe"
