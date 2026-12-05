param(
    [string]$RegistrationNumbers = "DRAFT",
    [string]$Section = "Section",
    [string]$OutputDirectory = "submission",
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
& $Python tools/package_release.py --registration-numbers $RegistrationNumbers --section $Section --output $OutputDirectory
if ($LASTEXITCODE -ne 0) { throw "Release checks/build/archive audit failed (exit $LASTEXITCODE)." }
