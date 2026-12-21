param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root

$releaseRoot = Join-Path $root "release"
$out = Join-Path $releaseRoot "影之刃零修改器"
if (Test-Path -LiteralPath $out) {
    Remove-Item -LiteralPath $out -Recurse -Force
}
New-Item -ItemType Directory -Path $out -Force | Out-Null

$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $csc)) {
    throw "找不到 .NET Framework 编译器：$csc"
}
$launcherSource = Join-Path $root "launcher\PBZTrainerLauncher.cs"
$launcherOut = Join-Path $out "影之刃零修改器.exe"
& $csc /nologo /target:winexe /optimize+ /r:System.Windows.Forms.dll `
    "/win32icon:$root\assets\app.ico" "/out:$launcherOut" $launcherSource
if ($LASTEXITCODE -ne 0) {
    throw "C# 启动器编译失败：$LASTEXITCODE"
}

Copy-Item -LiteralPath (Join-Path $root "manager.py") -Destination $out
Get-ChildItem -LiteralPath $root -Filter "pages_*.py" -File | Copy-Item -Destination $out
Copy-Item -LiteralPath (Join-Path $root "settings.example.json") -Destination $out
New-Item -ItemType Directory -Path (Join-Path $out "data"), (Join-Path $out "assets") -Force | Out-Null
Copy-Item -Path (Join-Path $root "data\*") -Destination (Join-Path $out "data") -Recurse -Force
Copy-Item -LiteralPath (Join-Path $root "assets\app.ico"), (Join-Path $root "assets\app.png") -Destination (Join-Path $out "assets") -Force

$pyCommand = Get-Command $Python -ErrorAction Stop
$pyHome = Split-Path -Parent $pyCommand.Source
if (-not (Test-Path -LiteralPath (Join-Path $pyHome "pythonw.exe"))) {
    throw "当前 Python 不包含 pythonw.exe：$pyHome"
}
$pyDest = Join-Path $out "python"
New-Item -ItemType Directory -Path $pyDest -Force | Out-Null
foreach ($name in @("python.exe", "pythonw.exe", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll")) {
    $srcFile = Join-Path $pyHome $name
    if (Test-Path -LiteralPath $srcFile) { Copy-Item -LiteralPath $srcFile -Destination $pyDest -Force }
}
Get-ChildItem -LiteralPath $pyHome -Filter "python*.dll" -File |
    Where-Object { $_.Name -ne "python3.dll" -and $_.Name -notmatch "^python3\d+\.dll$" } |
    Copy-Item -Destination $pyDest -Force
$verDll = Get-ChildItem -LiteralPath $pyHome -Filter "python3*.dll" -File |
    Where-Object { $_.Name -match "^python3\d+\.dll$" } | Select-Object -First 1
if ($verDll) { Copy-Item -LiteralPath $verDll.FullName -Destination $pyDest -Force }

robocopy (Join-Path $pyHome "DLLs") (Join-Path $pyDest "DLLs") /E /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "复制 Python DLLs 失败：$LASTEXITCODE" }
robocopy (Join-Path $pyHome "tcl") (Join-Path $pyDest "tcl") /E /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "复制 Tcl/Tk 失败：$LASTEXITCODE" }
robocopy (Join-Path $pyHome "Lib") (Join-Path $pyDest "Lib") /E /NFL /NDL /NJH /NJS /NP `
    /XD site-packages test idlelib turtledemo ensurepip venv | Out-Null
if ($LASTEXITCODE -ge 8) { throw "复制 Python 标准库失败：$LASTEXITCODE" }

Get-ChildItem -LiteralPath $out -Filter "*.py" -File | ForEach-Object {
    & $Python -m py_compile $_.FullName
    if ($LASTEXITCODE -ne 0) { throw "预编译 Python 源文件失败：$($_.Name)" }
}

$commit = ""
if ($env:GITHUB_ACTIONS -eq "true" -and $env:GITHUB_SHA) { $commit = $env:GITHUB_SHA }
if (-not $commit) {
    try {
        $commit = (Invoke-RestMethod -Uri "https://api.github.com/repos/guchenaaa/pbz-trainer/commits/main" -Headers @{"User-Agent"="PBZTrainer-Build"} -TimeoutSec 10).sha
    } catch { $commit = "" }
}
if (-not $commit) {
    try { $commit = (& git -C $root rev-parse HEAD 2>$null).Trim() } catch { $commit = "" }
}
if (-not $commit) { $commit = "unknown" }
$buildInfo = [ordered]@{
    version = "2.4"
    commit = $commit
    built_at = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
} | ConvertTo-Json
[System.IO.File]::WriteAllText((Join-Path $out "build_info.json"), $buildInfo, [System.Text.UTF8Encoding]::new($false))

Write-Host "Built: $launcherOut (commit $commit)"
