# Loads the invented building, and the links and addresses from the private files. Loading again changes nothing.
param([ValidateSet('demo', 'test')][string]$Copy = 'test')
. (Join-Path $PSScriptRoot 'common.ps1')
$settings = Get-CopySettings $Copy
Assert-Setup $settings
foreach ($file in $settings.Links, $settings.Addresses) {
    if (-not (Test-Path -LiteralPath (Join-Path $Root "private\$file"))) {
        throw "private\$file does not exist. docs\running-fairshare.md shows what belongs in it."
    }
}
try { $code = Invoke-Tool $settings @('python', '-m', 'fairshare.load', "/private/$($settings.Links)") }
finally { Start-Copy $settings }
exit $code
