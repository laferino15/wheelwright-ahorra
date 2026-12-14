param([string]$BaseUrl = 'http://127.0.0.1:8070', [int]$TimeoutSeconds = 20)
$ErrorActionPreference = 'Stop'
$checks = @()
foreach ($route in @('/web/login', '/shop')) {
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $response = Invoke-WebRequest -Uri ($BaseUrl.TrimEnd('/') + $route) -TimeoutSec $TimeoutSeconds -UseBasicParsing
        $checks += [pscustomobject]@{ route=$route; ok=($response.StatusCode -eq 200); status=[int]$response.StatusCode; milliseconds=$timer.ElapsedMilliseconds }
    } catch {
        $checks += [pscustomobject]@{ route=$route; ok=$false; status=0; milliseconds=$timer.ElapsedMilliseconds }
    } finally { $timer.Stop() }
}
[pscustomobject]@{ checked_at=(Get-Date).ToUniversalTime().ToString('o'); base_url=$BaseUrl; checks=$checks } | ConvertTo-Json -Depth 4
if ($checks.Where({ -not $_.ok }).Count -gt 0) { exit 1 }
