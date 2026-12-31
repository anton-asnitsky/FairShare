<#
Prepares this PC. Safe to run twice: it adds only what is missing and never shows a value.
    scripts\setup.ps1              the copy for the test bot (.env.test)
#>
param([ValidateSet('demo', 'test')][string]$Copy = 'test')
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
    FAIRSHARE_PORT               = { $settings.Port }
    FAIRSHARE_NOCODB_PORT        = { $settings.NocoPort }
    FAIRSHARE_ADDRESSES_FILE     = { "/private/$($settings.Addresses)" }
}
# The experiment has this key in .env, and the bot uses the same one (BR15.10).
$fromDotEnv = @('OPENAI_API_KEY')
$byHand = @('OPENAI_API_KEY', 'COMMITTEE_HEAD_TELEGRAM_ID', 'FAIRSHARE_FIRST_CASE_NUMBER')
# FairShare also starts without these.
$forEmail = @('GMAIL_CLIENT_ID', 'GMAIL_CLIENT_SECRET')
$forGemini = @('GEMINI_API_KEY')

function Read-Lines([string]$File) {
    if (Test-Path -LiteralPath $File) { [IO.File]::ReadAllLines($File) }
}
$lines = @(Read-Lines $path)
$dotEnv = @(Read-Lines (Join-Path $Root '.env'))

function Find-Setting([string]$Name, [string[]]$In = $script:lines) {
    # The last line counts, as it does for Docker Compose.
    $found = -1
    for ($i = 0; $i -lt $In.Count; $i++) {
        if ($In[$i] -match "^\s*(export\s+)?$Name\s*=") { $found = $i }
    }
    return $found
}
function Get-Value([int]$Index, [string[]]$In) { return ($In[$Index] -split '=', 2)[1] }
function Test-Filled([int]$Index, [string[]]$In = $script:lines) {
    if ($Index -lt 0) { return $false }
    return ((Get-Value $Index $In) -replace '\s+#.*$', '').Trim().Trim('"', "'") -ne ''
}

$copied = @()
foreach ($name in $fromDotEnv) {
    $index, $source = (Find-Setting $name), (Find-Setting $name $dotEnv)
    if ((Test-Filled $index) -or -not (Test-Filled $source $dotEnv)) { continue }
    $line = "$name=" + (Get-Value $source $dotEnv)
    if ($index -ge 0) { $lines[$index] = $line } else { $lines += $line }
    $copied += $name
}
$added = @()
foreach ($name in $wanted.Keys) {
    $index = Find-Setting $name
    if (Test-Filled $index) { continue }
    $line = "$name=" + (& $wanted[$name])
    if ($index -ge 0) { $lines[$index] = $line } else { $lines += $line }
    $added += $name
}
foreach ($name in $byHand + $forEmail + $forGemini) {
    if ((Find-Setting $name) -lt 0) { $lines += "$name="; $added += $name }
}

if ($added.Count -or $copied.Count) {
    # Written beside the file first, so that a stop in the middle cannot damage it.
    $new = "$path.new"
    [IO.File]::WriteAllText($new, (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding $false))
    Move-Item -LiteralPath $new -Destination $path -Force
}
foreach ($folder in 'private', 'backups') {
    $folderPath = Join-Path $Root $folder
    if (-not (Test-Path -LiteralPath $folderPath)) { New-Item -ItemType Directory -Path $folderPath | Out-Null }
}

if ($copied.Count) { Write-Host "Copied from .env: $($copied -join ', ')" }
if ($added.Count) { Write-Host "Added to $($settings.Env): $($added -join ', ')" }
if (-not ($added.Count + $copied.Count)) { Write-Host "$($settings.Env) was already complete." }
function Show-Empty([string]$Reason, [string[]]$Names) {
    $empty = @($Names | Where-Object { -not (Test-Filled (Find-Setting $_)) })
    if ($empty.Count) { Write-Host "$Reason, in $($settings.Env): $($empty -join ', ')" }
}
Show-Empty 'Still to be filled in by hand' $byHand
Show-Empty 'Needed only for sign-in by email' $forEmail
Show-Empty 'Needed only for the way back to Gemini' $forGemini
foreach ($file in $settings.Links, $settings.Addresses) {
    if (-not (Test-Path -LiteralPath (Join-Path $Root "private\$file"))) {
        Write-Host "Still to be written: private\$file (see docs\running-fairshare.md)"
    }
}
