# Saves both stores in one file in backups\. It holds account numbers: it stays on this PC.
param([ValidateSet('demo', 'test')][string]$Copy = 'demo')
. (Join-Path $PSScriptRoot 'common.ps1')
$settings = Get-CopySettings $Copy
Assert-Setup $settings
$file = "$($settings.Project)-$(Get-Date -Format 'yyyyMMdd-HHmmss').json"
try { $code = Invoke-Tool $settings @('python', '-m', 'fairshare.record_store.backup', 'backup', "/backups/$file") }
finally { Start-Copy $settings }
if ($code -eq 0) { Write-Host "Saved: backups\$file" }
exit $code
