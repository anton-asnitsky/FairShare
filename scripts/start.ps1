# Starts FairShare, or brings a running copy up to date. Safe to run twice.
param([ValidateSet('demo', 'test')][string]$Copy = 'demo')
. (Join-Path $PSScriptRoot 'common.ps1')
$settings = Get-CopySettings $Copy
Assert-Setup $settings
Start-Copy $settings
Write-Host "FairShare ($Copy) is running."
