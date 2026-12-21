param(
    [ValidateSet("x64", "arm64")]
    [string]$Arch = "x64",
    [ValidateSet("pyinstaller", "nuitka", "all")]
    [string]$Tool = "pyinstaller",
    [switch]$SkipTests,
    [switch]$RequireInstaller
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $command = Get-Command python -ErrorAction SilentlyContinue
    if (-not $command) {
        throw "Python not found. Create .venv or add python to PATH."
    }
    $Python = $command.Source
}

$hostArch = "x64"
if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") {
    $hostArch = "arm64"
} elseif ($env:PROCESSOR_ARCHITECTURE -ne "AMD64") {
    throw "Unsupported host architecture: $env:PROCESSOR_ARCHITECTURE"
}
if ($Arch -ne $hostArch) {
    throw "Cannot build $Arch on a $hostArch host. Build on a native $Arch machine or runner."
}

$initText = Get-Content (Join-Path $Root "src\segmentillion\__init__.py") -Raw
if ($initText -notmatch '__version__\s*=\s*"([^"]+)"') {
    throw "Could not read __version__ from src\segmentillion\__init__.py"
}
$Version = $Matches[1]
$BuildRoot = Join-Path $Root "build\windows\$Arch"
$DistRoot = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $DistRoot | Out-Null
Get-Process -Name "Segmentillion*" -ErrorAction SilentlyContinue | Stop-Process -Force

function Invoke-Checked {
    param(
        [string]$FilePath,
        [string[]]$Arguments
    )
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $output = & $FilePath @Arguments 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $previous
    $output | ForEach-Object { Write-Host $_ }
    if ($code -ne 0) {
        throw "Command failed ($code): $FilePath $($Arguments -join ' ')"
    }
}

function Test-PythonModule {
    param([string]$Name)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $Python -c "import $Name" 2>$null | Out-Null
    $code = $LASTEXITCODE
    $ErrorActionPreference = $previous
    return ($code -eq 0)
}

function New-PortableZip {
    param(
        [string]$SourceDir,
        [string]$ZipPath
    )
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path $ZipPath) {
        Remove-Item -LiteralPath $ZipPath -Force
    }
    [System.IO.Compression.ZipFile]::CreateFromDirectory(
        $SourceDir,
        $ZipPath,
        [System.IO.Compression.CompressionLevel]::Optimal,
        $false
    )
}

function Find-Iscc {
    $command = Get-Command iscc -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }
    $candidates = @()
    if (${env:ProgramFiles(x86)}) {
        $candidates += (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe")
    }
    if ($env:ProgramFiles) {
        $candidates += (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    }
    if ($env:LOCALAPPDATA) {
        $candidates += (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    }
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            return $candidate
        }
    }
    return $null
}

$script:installerJobs = @()

function Build-PyInstaller {
    if (-not (Test-PythonModule "PyInstaller")) {
        throw "PyInstaller is not installed. Run: uv sync --locked --extra build"
    }
    $base = Join-Path $BuildRoot "pyinstaller"
    $dist = Join-Path $base "dist"
    $work = Join-Path $base "work"
    New-Item -ItemType Directory -Force -Path $dist, $work | Out-Null

    Invoke-Checked $Python @(
        "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", $dist, "--workpath", $work, "Segmentillion.spec"
    )
    $appDir = Join-Path $dist "Segmentillion"
    $exe = Join-Path $appDir "Segmentillion.exe"
    if (-not (Test-Path $exe)) {
        throw "PyInstaller output missing: $exe"
    }
    Invoke-Checked $exe @("--version")

    New-PortableZip $appDir (Join-Path $DistRoot "Segmentillion-$Version-$Arch-portable.zip")

    $onefileDist = Join-Path $base "onefile"
    $onefileWork = Join-Path $base "work-onefile"
    New-Item -ItemType Directory -Force -Path $onefileDist, $onefileWork | Out-Null
    Invoke-Checked $Python @(
        "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", $onefileDist, "--workpath", $onefileWork, "SegmentillionPortable.spec"
    )
    $portableExe = Join-Path $onefileDist "Segmentillion-Portable.exe"
    if (-not (Test-Path $portableExe)) {
        throw "Portable executable missing: $portableExe"
    }
    Invoke-Checked $portableExe @("--version")
    Copy-Item -LiteralPath $portableExe -Destination (Join-Path $DistRoot "Segmentillion-$Version-$Arch-portable.exe") -Force
    $script:installerJobs += @{
        Source = $appDir
        Base = "Segmentillion-$Version-$Arch-Setup"
    }
}

function Build-Nuitka {
    if (-not (Test-PythonModule "nuitka")) {
        throw "Nuitka is not installed. Run: uv sync --locked --extra build"
    }
    $base = Join-Path $BuildRoot "nuitka"
    New-Item -ItemType Directory -Force -Path $base | Out-Null
    $nuitkaArgs = @(
        "-m", "nuitka",
        "--standalone",
        "--enable-plugin=pyside6",
        "--windows-console-mode=disable",
        "--windows-icon-from-ico=segmentillion_icon.ico",
        "--include-data-files=segmentillion_icon.ico=segmentillion_icon.ico",
        "--include-package=keyring.backends",
        "--product-name=Segmentillion",
        "--product-version=$Version",
        "--file-version=$Version",
        "--file-description=Segmentillion word processor",
        "--company-name=Berkay Gediz",
        "--copyright=Copyright 2025-2026 Berkay Gediz",
        "--output-dir=$base",
        "--output-filename=Segmentillion.exe",
        "src\segmentillion\main.py"
    )
    Invoke-Checked $Python $nuitkaArgs
    $exe = Get-ChildItem -Path $base -Recurse -Filter "Segmentillion.exe" -File | Select-Object -First 1
    if (-not $exe) {
        throw "Nuitka output missing Segmentillion.exe under $base"
    }
    Invoke-Checked $exe.FullName @("--version")
    $appDir = $exe.Directory.FullName
    New-PortableZip $appDir (Join-Path $DistRoot "Segmentillion-$Version-$Arch-nuitka-portable.zip")
    $script:installerJobs += @{
        Source = $appDir
        Base = "Segmentillion-$Version-$Arch-nuitka-Setup"
    }
}

function Build-Installer {
    param([hashtable]$Job)
    $iscc = Find-Iscc
    if (-not $iscc) {
        if ($RequireInstaller) {
            throw "ISCC.exe not found. Install Inno Setup 6.4 or newer."
        }
        Write-Warning "Inno Setup not found; skipping installer $($Job.Base).exe"
        return
    }
    $env:SEGMENTILLION_VERSION = $Version
    $env:SEGMENTILLION_ARCH = $Arch
    $env:SEGMENTILLION_SOURCE = $Job.Source
    $env:SEGMENTILLION_OUTPUT = $DistRoot
    $env:SEGMENTILLION_BASENAME = $Job.Base
    Push-Location (Join-Path $Root "installer")
    try {
        Invoke-Checked $iscc @("Segmentillion.iss")
    } finally {
        Pop-Location
    }
    $setup = Join-Path $DistRoot ($Job.Base + ".exe")
    if (-not (Test-Path $setup)) {
        throw "Installer output missing: $setup"
    }
}

if (-not $SkipTests) {
    $env:QT_QPA_PLATFORM = "offscreen"
    Invoke-Checked $Python @("tests\run_all.py")
    foreach ($suite in @(
        "packages\imgomni-pil\tests\run_all.py"
    )) {
        Invoke-Checked $Python @($suite)
    }
}

if ($Tool -eq "pyinstaller" -or $Tool -eq "all") {
    Build-PyInstaller
}
if ($Tool -eq "nuitka" -or $Tool -eq "all") {
    Build-Nuitka
}
foreach ($job in $script:installerJobs) {
    Build-Installer $job
}

$checksumFiles = Get-ChildItem -Path $DistRoot -File | Where-Object {
    $_.Name -like "Segmentillion-$Version-$Arch-*" -and ($_.Extension -eq ".exe" -or $_.Extension -eq ".zip")
} | Sort-Object Name
$lines = @()
foreach ($file in $checksumFiles) {
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $lines += "$hash  $($file.Name)"
}
$lines | Set-Content -Encoding ascii (Join-Path $DistRoot "SHA256SUMS-$Version-$Arch-windows.txt")

Write-Host "Built artifacts:"
foreach ($file in $checksumFiles) {
    Write-Host "  $($file.FullName)"
}
