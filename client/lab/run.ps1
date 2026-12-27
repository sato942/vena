# SPDX-License-Identifier: AGPL-3.0-only
# Run from any directory with Blood 0.0.23 on PATH. Results stay in a new scratch folder.
param([string]$CoreDirectory, [switch]$Idle)

$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $PSScriptRoot
$work = Join-Path ([IO.Path]::GetTempPath()) ("VenaBench-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
Write-Output "Lab folder $work"
foreach ($name in @('*.blood','app.png','art.png','window.cpp','core.h')) {
    Copy-Item -Path (Join-Path $src $name) -Destination $work
}
$variants = @('ui')
if ($CoreDirectory) {
    $expected = @{
        'libsimplex.dll'='11026540BF5DCD5DA38070D9A5DC761FACE4654A441FF016BB9F19CB5BE6C1A7'
        'libcrypto-3-x64.dll'='0BBB6D9589AC76271B07A8657444BB07C3448952E67F69211A5065DE187451E2'
    }
    $lib = New-Item -ItemType Directory -Path (Join-Path $work 'core')
    foreach ($name in $expected.Keys) {
        $copy = Copy-Item -LiteralPath (Join-Path $CoreDirectory $name) -Destination $lib.FullName -PassThru
        if ((Get-FileHash -LiteralPath $copy.FullName).Hash -ne $expected[$name]) {throw "Unexpected build of $name"}
    }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'core.h') -Destination $work
    $variants = @('ui', 'standard', 'lean')
}
Push-Location $work
try {
    $env:BLOOD_CPU = 'x86-64'
    blood build --release -o VenaLab.exe
    if ($LASTEXITCODE) {throw 'Build failed'}
    foreach ($variant in $variants) {
        $options = if ($Idle) {'--idle --stress'} else {'--bench --stress'}
        if ($variant -ne 'ui') {$options += ' --core'}
        if ($variant -eq 'lean') {$options += ' --lean'}
        $timer = [Diagnostics.Stopwatch]::StartNew()
        $process = Start-Process -WindowStyle Hidden -PassThru -FilePath "$work\VenaLab.exe" -WorkingDirectory $work -ArgumentList $options
        $rows = while (!$process.HasExited) {
            $process.Refresh()
            [string]::Format([Globalization.CultureInfo]::InvariantCulture, '{0:F3},{1:F2},{2:F2},{3:F4}',
                $timer.Elapsed.TotalSeconds,($process.PrivateMemorySize64/1MB),($process.WorkingSet64/1MB),$process.CPU)
            Start-Sleep -Milliseconds $(if ($Idle) {1000} else {100})
        }
        if ($process.ExitCode -ne 0) {throw "$variant failed with exit code $($process.ExitCode)"}
        $rows | Set-Content -Encoding ascii "$variant-memory.csv"
        if (!$Idle) {Copy-Item timings.csv "$variant-frames.csv"}
        Write-Output "$variant passed"
    }
} finally { Pop-Location }
