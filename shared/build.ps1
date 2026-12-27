# SPDX-License-Identifier: AGPL-3.0-only
# Build the isolated Windows two-view prototype. No interaction with user profiles.
param(
    [Parameter(Mandatory=$true)][string]$JsonDirectory,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference='Stop'
$base=Split-Path -Parent $PSScriptRoot
$app=Join-Path $env:ProgramFiles 'SimpleX\app'
if (-not (Test-Path -LiteralPath "$app\common-desktop-7.1.10-cb5c5849c5f57217bad2fd2895c466ae.jar")) {
    throw 'SimpleX Desktop 7.1.10 for Windows is required'
}
$dest=(New-Item -ItemType Directory -Force -Path $OutputDirectory).FullName
$bin=(New-Item -ItemType Directory -Force -Path "$dest\runtime").FullName
$classes=(New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("VenaAdapter-"+[guid]::NewGuid().ToString('N')))).FullName
& "$base\live\build.ps1" -SharedView -JsonDirectory $JsonDirectory -OutputDirectory $bin
if ($LASTEXITCODE) {throw 'Native shared view failed'}
& javac --release 25 -encoding UTF-8 -proc:none -cp "$app\*" -d $classes "$PSScriptRoot\Lab.java" "$PSScriptRoot\Bridge.java" "$PSScriptRoot\Shared.java"
if ($LASTEXITCODE) {throw 'Desktop adapter failed'}
& jar --create --file "$bin\shared.jar" --main-class vena.Shared -C $classes .
if ($LASTEXITCODE) {throw 'Could not package Desktop adapter'}
& clang++ -std=c++17 -O2 -fms-runtime-lib=dll -fuse-ld=lld "$PSScriptRoot\start.cpp" -o "$dest\Start shared test.exe" -luser32 -lole32 -lshell32 -luuid -Xlinker /SUBSYSTEM:WINDOWS
if ($LASTEXITCODE) {throw 'Test launcher failed'}
Write-Output "$dest\Start shared test.exe"
