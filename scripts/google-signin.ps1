# Signs in at Google once, so that FairShare can send the emails with sign-in codes. It may do nothing else there.
# Running it again renews the sign-in. A running FairShare goes on and needs no restart.
param([ValidateSet('demo', 'test')][string]$Copy = 'test')
. (Join-Path $PSScriptRoot 'common.ps1')
$settings = Get-CopySettings $Copy
Assert-Setup $settings

# A port that is free now. Only this PC can reach it, and only while this script runs.
$probe = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback), 0
$probe.Start()
$port = $probe.LocalEndpoint.Port
$probe.Stop()

# --no-deps: no other container is started or changed.
$run = @('run', '--rm', '--build', '--no-deps', '-T', '--publish', "127.0.0.1:${port}:${port}",
    'tool', 'python', '-m', 'fairshare.google_signin', "$port")
$before = Get-Location
try {
    Set-Location -LiteralPath $Root
    & docker compose --project-name $settings.Project --env-file $settings.Env @run | ForEach-Object {
        Write-Host $_
        if ($_ -match '^https://accounts\.google\.com/o/oauth2/v2/auth\?[A-Za-z0-9%&=._~+-]+$') {
            try { Start-Process $_ } catch { Write-Host 'The browser could not be opened. Copy the address into it.' }
        }
    }
    $code = $LASTEXITCODE
}
finally { Set-Location -LiteralPath $before }
exit $code
