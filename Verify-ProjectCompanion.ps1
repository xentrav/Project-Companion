# Checks every app file against SHA256SUMS.txt. Safe to run any time; changes nothing.
#   Verify.bat                      (double-click)
#   Verify-ProjectCompanion.ps1 -Path D:\Codes\Project-Companion
param([string]$Path = $PSScriptRoot, [switch]$Quiet)

$ErrorActionPreference = 'Stop'
$manifest = Join-Path $Path 'SHA256SUMS.txt'
if (-not (Test-Path $manifest)) {
    Write-Host "SHA256SUMS.txt not found in $Path" -ForegroundColor Red
    exit 2
}

$bad = @()
$known = @{}
$count = 0
foreach ($line in (Get-Content $manifest)) {
    if ($line -match '^([0-9a-fA-F]{64})\s+(.+)$') {
        $expected = $Matches[1].ToLower()
        $rel = $Matches[2].Trim()
        $known[$rel.ToLower()] = $true
        $count++
        $file = Join-Path $Path ($rel -replace '/', [regex]::Escape([string][IO.Path]::DirectorySeparatorChar))
        if (-not (Test-Path $file)) { $bad += "MISSING   $rel"; continue }
        $actual = (Get-FileHash -Algorithm SHA256 -Path $file).Hash.ToLower()
        if ($actual -ne $expected) { $bad += "MODIFIED  $rel" }
    }
}

# Files that are not part of the official release (ignoring the private Python, models and generated files).
$extra = @()
$skip = '^(python|models|\.git)(/|$)|(^|/)__pycache__(/|$)'
Get-ChildItem -Path $Path -Recurse -File -Force | ForEach-Object {
    $rel = $_.FullName.Substring($Path.TrimEnd('\', '/').Length + 1).Replace('\', '/')
    if ($rel -match $skip -or $rel -match '\.pyc$' -or $rel -in @('SHA256SUMS.txt', 'install-verification.txt', 'config.json')) { return }
    if (-not $known.ContainsKey($rel.ToLower())) { $extra += "EXTRA     $rel" }
}

$manifestHash = (Get-FileHash -Algorithm SHA256 -Path $manifest).Hash.ToLower()
if (-not $Quiet) {
    Write-Host ''
    Write-Host "Checked $count files against SHA256SUMS.txt"
    Write-Host "SHA256SUMS.txt SHA-256: $manifestHash"
    Write-Host '(Compare that value with the one published by the author to confirm the manifest itself is genuine.)'
    foreach ($b in $bad) { Write-Host "  $b" -ForegroundColor Red }
    foreach ($e in $extra) { Write-Host "  $e" -ForegroundColor Yellow }
}
if ($bad.Count -gt 0) {
    if (-not $Quiet) { Write-Host 'RESULT: files do NOT match the official release.' -ForegroundColor Red }
    exit 1
}
if (-not $Quiet) { Write-Host "RESULT: all $count files match the official release." -ForegroundColor Green }
exit 0
