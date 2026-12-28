# Loads the invented building and the links from the private file. Loading again changes nothing.
param([ValidateSet('demo', 'test')][string]$Copy = 'demo')
. (Join-Path $PSScriptRoot 'common.ps1')
$settings = Get-CopySettings $Copy
Assert-Setup $settings
if (-not (Test-Path -LiteralPath (Join-Path $Root "private\$($settings.Links)"))) {
    throw "private\$($settings.Links) does not exist. docs\running-fairshare.md shows what belongs in it."
}
try { $code = Invoke-Tool $settings @('python', '-m', 'fairshare.load', "/private/$($settings.Links)") }
finally { Start-Copy $settings }
exit $code
