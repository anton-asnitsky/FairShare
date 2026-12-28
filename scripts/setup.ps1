<#
Prepares this PC. Safe to run twice: it adds only what is missing and never shows a value.
    scripts\setup.ps1              the copy for the demo bot (.env)
    scripts\setup.ps1 -Copy test   the copy for the test bot (.env.test)
#>
param([ValidateSet('demo', 'test')][string]$Copy = 'demo')
. (Join-Path $PSScriptRoot 'common.ps1')

function New-Secret([int]$Length) {
    $letters = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'.ToCharArray()
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $byte = New-Object byte[] 1
    $made = New-Object Text.StringBuilder
    while ($made.Length -lt $Length) {
        $random.GetBytes($byte)
        # Higher bytes are thrown away, so that every letter is equally likely.
        if ($byte[0] -lt 228) { [void]$made.Append($letters[$byte[0] % 57]) }
    }
    $random.Dispose()
    return $made.ToString()
}

$settings = Get-CopySettings $Copy
$path = Join-Path $Root $settings.Env
$wanted = [ordered]@{
    FAIRSHARE_SECRET             = { New-Secret 48 }
    # NocoDB asks for a capital letter, a digit and a special character.
    FAIRSHARE_NOCODB_PASSWORD    = { (New-Secret 32) + '-Aa1' }
    FAIRSHARE_NOCODB_JWT_SECRET  = { New-Secret 48 }
    # Made once and never replaced: with another key no resident could sign in any more.
    FAIRSHARE_FINGERPRINT_KEY    = { New-Secret 48 }
}
if ($Copy -eq 'test') {
    $wanted.FAIRSHARE_PORT = { $settings.Port }
    $wanted.FAIRSHARE_NOCODB_PORT = { $settings.NocoPort }
    $wanted.FAIRSHARE_ADDRESSES_FILE = { "/private/$($settings.Addresses)" }
}
$byHand = @('GEMINI_API_KEY', 'COMMITTEE_HEAD_TELEGRAM_ID', 'FAIRSHARE_FIRST_CASE_NUMBER')
# FairShare also starts without these; only the emails with sign-in codes need them.
$optional = @('GMAIL_CLIENT_ID', 'GMAIL_CLIENT_SECRET')

$lines = @()
if (Test-Path -LiteralPath $path) { $lines = @([IO.File]::ReadAllLines($path)) }

function Find-Setting([string]$Name) {
    # The last line counts, as it does for Docker Compose.
    $found = -1
    for ($i = 0; $i -lt $script:lines.Count; $i++) {
        if ($script:lines[$i] -match "^\s*(export\s+)?$Name\s*=") { $found = $i }
    }
    return $found
}
function Test-Filled([int]$Index) {
    if ($Index -lt 0) { return $false }
    $value = ($script:lines[$Index] -split '=', 2)[1]
    return ($value -replace '\s+#.*$', '').Trim().Trim('"', "'") -ne ''
}

$added = @()
foreach ($name in $wanted.Keys) {
    $index = Find-Setting $name
    if (Test-Filled $index) { continue }
    $line = "$name=" + (& $wanted[$name])
    if ($index -ge 0) { $lines[$index] = $line } else { $lines += $line }
    $added += $name
}
foreach ($name in $byHand + $optional) { if ((Find-Setting $name) -lt 0) { $lines += "$name="; $added += $name } }

if ($added.Count) {
    # Written beside the file first, so that a stop in the middle cannot damage it.
    $new = "$path.new"
    [IO.File]::WriteAllText($new, (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding $false))
    Move-Item -LiteralPath $new -Destination $path -Force
}
foreach ($folder in 'private', 'backups') {
    $folderPath = Join-Path $Root $folder
    if (-not (Test-Path -LiteralPath $folderPath)) { New-Item -ItemType Directory -Path $folderPath | Out-Null }
}

if ($added.Count) { Write-Host "Added to $($settings.Env): $($added -join ', ')" } else { Write-Host "$($settings.Env) was already complete." }
$empty = @($byHand | Where-Object { -not (Test-Filled (Find-Setting $_)) })
if ($empty.Count) { Write-Host "Still to be filled in by hand in $($settings.Env): $($empty -join ', ')" }
$later = @($optional | Where-Object { -not (Test-Filled (Find-Setting $_)) })
if ($later.Count) { Write-Host "Needed only for sign-in by email, in $($settings.Env): $($later -join ', ')" }
foreach ($file in $settings.Links, $settings.Addresses) {
    if (-not (Test-Path -LiteralPath (Join-Path $Root "private\$file"))) {
        Write-Host "Still to be written: private\$file (see docs\running-fairshare.md)"
    }
}
