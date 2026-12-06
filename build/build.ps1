# photokit 一键重新打包脚本（默认单文件版）
# 用法：在项目根目录执行  powershell -ExecutionPolicy Bypass -File build\build.ps1
#      加 -OneDir 改为文件夹版（启动更快，但要连同整个目录一起分发）
#      加 -Clean 丢弃全部缓存重新构建（会慢一些）
#
# 依赖与中间产物全部放在本文件夹：.venv、work、dist。
# 单文件版产出项目根目录的 photokit-gui.exe；文件夹版产出 photokit-gui\ 目录。

param(
    [switch]$OneDir,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'

$BuildDir = $PSScriptRoot
$ProjectDir = Split-Path $BuildDir -Parent
$VenvDir = Join-Path $BuildDir '.venv'
$VenvPy = Join-Path $VenvDir 'Scripts\python.exe'
$SpecFile = Join-Path $BuildDir 'photokit_gui.spec'

if ($OneDir) {
    $env:PHOTOKIT_BUILD_ONEDIR = '1'
    $WorkDir = Join-Path $BuildDir 'work-dir'
    $DistDir = Join-Path $BuildDir 'dist-dir'
} else {
    $env:PHOTOKIT_BUILD_ONEDIR = ''
    $WorkDir = Join-Path $BuildDir 'work'
    $DistDir = Join-Path $BuildDir 'dist'
}

# 1. 构建用的虚拟环境，已存在就直接复用
if (-not (Test-Path $VenvPy)) {
    Write-Host "[1/3] 创建构建环境：$VenvDir"
    python -m venv $VenvDir
} else {
    Write-Host "[1/3] 复用构建环境：$VenvDir"
}

# 2. 依赖（运行依赖 + 界面依赖 + 打包工具）
Write-Host "[2/3] 检查依赖"
& $VenvPy -m pip install --disable-pip-version-check -q `
    -r (Join-Path $ProjectDir 'requirements.txt') `
    "PySide6-Essentials>=6.6,<6.12" `
    pyinstaller
if ($LASTEXITCODE -ne 0) { throw '依赖安装失败' }

# 3. 打包
Write-Host "[3/3] 打包"
$arguments = @(
    '-m', 'PyInstaller',
    '--noconfirm',
    '--distpath', $DistDir,
    '--workpath', $WorkDir
)
if ($Clean) { $arguments += '--clean' }
$arguments += $SpecFile

# PyInstaller 沿 PATH 解析依赖 DLL，Anaconda、Trae 等目录里的同名文件会被误收：
# Anaconda 的 icuuc.dll 版本与 Qt 需要的不一致，打包后导入 QtGui 直接失败。
# 打包阶段只保留解释器和系统目录。
$BasePython = (& $VenvPy -c "import sys; print(sys.base_prefix)").Trim()
$CleanPath = @(
    (Join-Path $VenvDir 'Scripts'),
    $BasePython,
    (Join-Path $env:SystemRoot 'System32'),
    $env:SystemRoot,
    (Join-Path $env:SystemRoot 'System32\Wbem'),
    (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0')
) -join ';'
$OriginalPath = $env:PATH
$env:PATH = $CleanPath
try {
    & $VenvPy @arguments
    if ($LASTEXITCODE -ne 0) { throw '打包失败' }
} finally {
    $env:PATH = $OriginalPath
}

# 4. 把成品同步到项目根目录
if ($OneDir) {
    $sourceDir = Join-Path $DistDir 'photokit-gui'
    $targetDir = Join-Path $ProjectDir 'photokit-gui'
    if (-not (Test-Path $sourceDir)) { throw "未生成打包目录：$sourceDir" }
    robocopy $sourceDir $targetDir /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "同步成品失败，robocopy 退出码 $LASTEXITCODE" }
    $size = [math]::Round((Get-ChildItem $targetDir -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
    Write-Host "完成：$targetDir（整个目录 $size MB）"
} else {
    $sourceExe = Join-Path $DistDir 'photokit-gui.exe'
    $targetExe = Join-Path $ProjectDir 'photokit-gui.exe'
    if (-not (Test-Path $sourceExe)) { throw "未生成：$sourceExe" }
    Copy-Item -Path $sourceExe -Destination $targetExe -Force
    $size = [math]::Round((Get-Item $targetExe).Length / 1MB, 1)
    Write-Host "完成：$targetExe（$size MB）"
}
