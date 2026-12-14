$ErrorActionPreference = 'Stop'
$python = 'C:/Users/LaferinoX/Desktop/odoo19-local/odoo/.venv/Scripts/python.exe'
$odoo = 'C:/Users/LaferinoX/Desktop/odoo19-local/odoo/odoo-bin'
$config = 'C:/Users/LaferinoX/Desktop/odoo19-local/wheelwright-ahorra.conf'
$existing = Get-NetTCPConnection -LocalPort 8070 -State Listen -ErrorAction SilentlyContinue
if ($existing) { Write-Output 'Odoo ya tiene abierto el puerto 8070.'; exit 0 }
$server = Start-Process -FilePath $python -ArgumentList @($odoo,'-c',$config,'-d','wheelwright_ahorra_dev','--http-interface=127.0.0.1','--max-cron-threads=0','--limit-time-real=0') -WindowStyle Hidden -WorkingDirectory $PSScriptRoot -RedirectStandardOutput (Join-Path $PSScriptRoot 'odoo-estable.out.log') -RedirectStandardError (Join-Path $PSScriptRoot 'odoo-estable.err.log') -PassThru

$env:WAH_DEADLINE_SERVER_PID = [string]$server.Id
try {
    Start-Process -FilePath $python -ArgumentList @($odoo,'shell','-c',$config,'-d','wheelwright_ahorra_dev','--no-http','--max-cron-threads=0') -WindowStyle Hidden -WorkingDirectory $PSScriptRoot -RedirectStandardInput (Join-Path $PSScriptRoot 'ejecutar_plazos_local.stdin') -RedirectStandardOutput (Join-Path $PSScriptRoot 'odoo-plazos.out.log') -RedirectStandardError (Join-Path $PSScriptRoot 'odoo-plazos.err.log')
} finally {
    Remove-Item Env:WAH_DEADLINE_SERVER_PID
}
$server | Select-Object Id