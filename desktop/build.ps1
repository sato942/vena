# SPDX-License-Identifier: AGPL-3.0-only
param(
    [Parameter(Mandatory=$true)][string]$JsonDirectory,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference='Stop'
$base=Split-Path -Parent $PSScriptRoot
$app=Join-Path $env:ProgramFiles 'SimpleX\app'
$required=@{
    'common-desktop-7.1.10-cb5c5849c5f57217bad2fd2895c466ae.jar'='91339C6AE15523471A6D9652BA723BA1D839549573093BE1C39B11BC96A2CC0B'
    'desktop-jvm-7.1.10-d5a88d4cb6a4ff57892d789d795446.jar'='D3B1211B757763B9D284317918F8DE1170424F92E32B3E08DBA288A377B45153'
    'resources\libapp-lib.dll'='5E36931C0BE3D883CC3A845E63DFE03FA3FFFAF200F9F9EEEF5770D70E5786FA'
    'resources\libsimplex.dll'='AEBF3D15193FE1974C7F3A3265D01B4CB63E9D0F8FBCE32500AA601FFDF44092'
    'resources\libcrypto-3-x64.dll'='B4FF21EA42B217D201071C12594F832F9C3AD13CA1EF22BC0A993709F06372C3'
}
foreach ($file in $required.Keys) {
    if((Get-FileHash -LiteralPath (Join-Path $app $file)).Hash -ne $required[$file]) {throw "Unsupported SimpleX component $file"}
}
$dest=(New-Item -ItemType Directory -Force -Path $OutputDirectory).FullName
# Keep each launcher paired with its own JAR and view, even during an upgrade.
$revision=2
$bin=(New-Item -ItemType Directory -Force -Path "$dest\runtime\$revision").FullName
$classes=(New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("VenaDesktop-"+[guid]::NewGuid().ToString('N')))).FullName
& "$base\live\build.ps1" -SharedView -Desktop -JsonDirectory $JsonDirectory -OutputDirectory $bin
if ($LASTEXITCODE) {throw 'Native view failed'}
(Get-FileHash -LiteralPath "$bin\VenaView.exe").Hash | Set-Content -LiteralPath "$classes\view.sha256" -Encoding ascii
& javac --release 25 -encoding UTF-8 -proc:none -cp "$app\*" -d $classes "$PSScriptRoot\Host.java" "$PSScriptRoot\Profile.java" "$PSScriptRoot\View.java" "$PSScriptRoot\Backup.java"
if ($LASTEXITCODE) {throw 'Desktop connector failed'}
& jar --create --file "$bin\desktop.jar" --main-class vena.desktop.Host -C $classes .
if ($LASTEXITCODE) {throw 'Could not package Desktop connector'}
& clang++ -std=c++17 -O2 -fms-runtime-lib=dll -fuse-ld=lld "-DVENA_DESKTOP_REVISION=$revision" "$PSScriptRoot\start.cpp" -o "$dest\SimpleX and Vena.exe" -luser32 -lole32 -lshell32 -luuid -Xlinker /SUBSYSTEM:WINDOWS -Xlinker /Brepro
if ($LASTEXITCODE) {throw 'Launcher failed'}
Copy-Item -LiteralPath "$PSScriptRoot\README.md","$base\LICENSE" -Destination $dest
Write-Output "$dest\SimpleX and Vena.exe"
