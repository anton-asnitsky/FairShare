# Shared by the other scripts. ASCII only, so that every PowerShell version reads it the same way.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot

# Each copy of FairShare has its own settings, containers, ports, data and bot (BR11.9).
# This folder knows only the test copy. Every script asks here first, so the demo is refused before
# anything is read, started or changed (BR16.1).
function Get-CopySettings([string]$Copy) {
    if ($Copy -ne 'test') { throw 'The demo has its own folder. This folder works only with the test copy.' }
    return @{ Env = '.env.test'; Project = 'fairshare-full-test'; Links = 'links.test.json'; Addresses = 'addresses.test.json'; Port = '8041'; NocoPort = '18091' }
}

function Assert-Setup([hashtable]$Settings) {
    if (-not (Test-Path -LiteralPath (Join-Path $Root $Settings.Env))) {
        throw "$($Settings.Env) does not exist yet. Run scripts\setup.ps1 first."
    }
}

function Invoke-Compose([hashtable]$Settings, [string[]]$Arguments) {
    $before = Get-Location
    try {
        Set-Location -LiteralPath $Root
        & docker compose --project-name $Settings.Project --env-file $Settings.Env @Arguments | Out-Host
        return $LASTEXITCODE
    }
    finally { Set-Location -LiteralPath $before }
}

function Start-Copy([hashtable]$Settings) {
    if ((Invoke-Compose $Settings @('up', '--detach', '--build', '--wait')) -ne 0) {
        throw 'FairShare did not start. See the reason with: docker compose --project-name ' + $Settings.Project + ' --env-file ' + $Settings.Env + ' logs service'
    }
}

# Loading, backup and restore use the data alone, so the service is stopped meanwhile.
function Invoke-Tool([hashtable]$Settings, [string[]]$Command) {
    if ((Invoke-Compose $Settings @('stop', 'service')) -ne 0) { throw 'The service could not be stopped.' }
    return Invoke-Compose $Settings (@('run', '--rm', '--build', 'tool') + $Command)
}
