param([string]$Python = "python")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
& $Python tools/package_release.py --build-only
if ($LASTEXITCODE -ne 0) { throw "Executable build failed (exit $LASTEXITCODE)." }
