# SPDX-License-Identifier: AGPL-3.0-only
# Build a separate personal client. Inputs are read only, without a bot or chat profile.
param(
    [Parameter(Mandatory=$true,ParameterSetName='Personal')][string]$CoreDirectory,
    [Parameter(Mandatory=$true,ParameterSetName='Personal')][string]$ArchiveDirectory,
    [Parameter(Mandatory=$true,ParameterSetName='Shared')][switch]$SharedView,
    [Parameter(ParameterSetName='Shared')][switch]$Desktop,
    [Parameter(Mandatory=$true)][string]$JsonDirectory,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $PSScriptRoot
if (!$SharedView) { $core = (Resolve-Path -LiteralPath $CoreDirectory).Path }
$json = (Resolve-Path -LiteralPath $JsonDirectory).Path
$dest = (New-Item -ItemType Directory -Force -Path $OutputDirectory).FullName
$work = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ("VenaBuild-"+[guid]::NewGuid().ToString("N")))).FullName
$expected = @{
    'libsimplex.dll' = '9D5D1C324828518D6C7AA9A750DB0C92AF527FC7F1BC36F5360BE727B8CC6789'
    'libcrypto-3-x64.dll' = '4BDB1D26D8B76A1E072897A9546AE5B8ED6E0681AF10E2D00AE6D2C20F1FFF28'
    'yyjson.c' = 'AC2E9BBB2E2D9149D90878D40506A1D624FA0B33C979A11B61075C54782C6D6A'
    'yyjson.h' = '175867C5493A5DF648CEC566717FA1C29AA2F6096F5F0CF1EFAD0B65E1F6D7B3'
    'LICENSE' = '45E384D3D52C73CBA3A64D6E6C25D47CD738CD8A55C30629E3201046EDA62947'
}
foreach ($name in $expected.Keys) {
    if ($SharedView -and $name -like '*.dll') { continue }
    $from = if ($name -like '*.dll') {$core} else {$json}
    $path = Join-Path $from $name
    if ((Get-FileHash -LiteralPath $path).Hash -ne $expected[$name]) {throw "Unexpected build input $name"}
}
foreach ($f in 'host.blood','paint.blood','window.cpp','art.png','app.png') {
    Copy-Item -LiteralPath (Join-Path $base $f) -Destination $work
}
foreach ($f in 'core.h','bridge.hpp','migration.hpp','people.hpp','account.hpp','item.hpp','guard.hpp','hosting.hpp','hosting.blood','attachment.hpp','attachment.blood',
                'share.hpp','share.blood','commands.hpp','commands.blood','mentions.hpp','mentions.blood','connect.hpp','connect.blood','catalog.hpp','catalog.blood','network.hpp','network.blood','member_contact.hpp',
                'identities.hpp','identities.blood','permissions.hpp','permissions.blood','group_menu.hpp','group_menu.blood','batch.blood','post_batch.hpp','post_batch.blood',
                'channels.hpp','channels.blood','pictures.hpp','picture_edit.hpp','pictures.blood',
                'package.blood','main.blood','menu.blood','session.blood','people.blood','account.blood','item.blood','guard.blood','guard_members.blood','view.blood') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $f) -Destination $work
}
Copy-Item -LiteralPath "$json\yyjson.c","$json\yyjson.h" -Destination $work
if ($SharedView) {
    # The shared view has no migration or database access.
    Set-Content -Path "$work\miniz.c" -Value '' -Encoding ascii
    Copy-Item -LiteralPath "$base\shared\pipes.hpp" -Destination $work
    $defines = "#define VENA_SHARED 1" + [Environment]::NewLine
    if ($Desktop) { $defines += "#define VENA_DESKTOP 1" + [Environment]::NewLine }
    ($defines + (Get-Content "$work\core.h" -Raw)) | Set-Content "$work\core.h" -Encoding utf8
} else {
    $archive = (Resolve-Path -LiteralPath $ArchiveDirectory).Path
    $inputs = @{
        'miniz.c'='E2C1AEB66EEF9191D8C3FEB164DB2DEF2335A61D039BF04ED849F6B042433B30'
        'miniz.h'='B53B62ED122E559B8F679E3CB787A0B0035FE87A58F909DA0E44931678F4E85F'
        'LICENSE'='0115478D567121238CF6CC1C0C361926CF07A49D9E4C9E66DA97FAC6A01646B3'
    }
    foreach ($file in $inputs.Keys) {
        if ((Get-FileHash -LiteralPath "$archive\$file").Hash -ne $inputs[$file]) {throw "Unexpected miniz input $file"}
    }
    Copy-Item -LiteralPath "$archive\miniz.c","$archive\miniz.h" -Destination $work
    Copy-Item -LiteralPath "$archive\LICENSE" -Destination "$dest\miniz-LICENSE.txt"
}
$oldCpu = $env:BLOOD_CPU
Push-Location $work
try {
    $env:BLOOD_CPU='x86-64'
    blood check
    if ($LASTEXITCODE) {throw 'Blood check failed'}
    blood lint
    if ($LASTEXITCODE) {throw 'Blood lint failed'}
    blood build --release -o "$work\Vena.exe"
    if ($LASTEXITCODE) {throw 'Release build failed'}
    if ($SharedView) {
        $exe = if ($Desktop) { 'VenaView.exe' } else { 'VenaShared.exe' }
    } else {
        $exe = 'Vena.exe'
        New-Item -ItemType Directory -Force -Path "$dest\core" | Out-Null
        Copy-Item -LiteralPath "$core\libsimplex.dll","$core\libcrypto-3-x64.dll" -Destination "$dest\core"
    }
    Copy-Item -LiteralPath "$json\LICENSE" -Destination "$dest\yyjson-LICENSE.txt"
    Copy-Item -LiteralPath "$work\Vena.exe" -Destination "$dest\$exe"
    Write-Output "$dest\$exe"
} finally {
    Pop-Location
    $env:BLOOD_CPU=$oldCpu
}
