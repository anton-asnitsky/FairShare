<#
Fills an EMPTY copy from a backup. Existing data is never overwritten: the restore then stops.
    scripts\restore.ps1 -File backups\fairshare-20261228-120000.json [-Copy test]
#>
param(
    [Parameter(Mandatory)][string]$File,
    [ValidateSet('demo', 'test')][string]$Copy = 'demo'
)
. (Join-Path $PSScriptRoot 'common.ps1')
$settings = Get-CopySettings $Copy
Assert-Setup $settings
$name = Split-Path -Leaf $File
if (-not (Test-Path -LiteralPath (Join-Path $Root "backups\$name"))) { throw "backups\$name does not exist." }
$code = Invoke-Tool $settings @('python', '-m', 'fairshare.record_store.backup', 'restore', "/backups/$name")
if ($code -ne 0) {
    Write-Host 'The restore did not succeed, so the service stays stopped. scripts\start.ps1 starts it again.'
    exit $code
}
Start-Copy $settings
