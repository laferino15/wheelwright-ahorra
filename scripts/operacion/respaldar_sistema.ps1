param(
    [string]$PythonPath = 'C:/Users/LaferinoX/Desktop/odoo19-local/odoo/.venv/Scripts/python.exe',
    [string]$OdooPath = 'C:/Users/LaferinoX/Desktop/odoo19-local/odoo/odoo-bin',
    [string]$ConfigPath = 'C:/Users/LaferinoX/Desktop/odoo19-local/wheelwright-ahorra.conf',
    [string]$PostgresBin = 'C:/Program Files/PostgreSQL/18/bin',
    [string]$Database = 'wheelwright_ahorra_dev',
    [string]$Destination = (Join-Path $PSScriptRoot 'backups-locales')
)
$ErrorActionPreference = 'Stop'
foreach ($file in @($PythonPath, $OdooPath, $ConfigPath)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "No existe el archivo requerido: $file" }
}
if ($Database -notmatch '^[a-zA-Z0-9_]+$') { throw 'Nombre de base inválido.' }
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$archive = Join-Path $Destination ($Database + '-' + $stamp + '.zip')
if (Test-Path -LiteralPath $archive) { throw 'El archivo de destino ya existe.' }
# La configuración privada queda en disco: nunca se imprime ni se pasa la contraseña por argumentos.
if (-not (Test-Path -LiteralPath (Join-Path $PostgresBin 'pg_dump.exe'))) { throw 'No se encontró pg_dump.exe en PostgresBin.' }
& $PythonPath $OdooPath db -c $ConfigPath --pg_path $PostgresBin dump $Database $archive
if ($LASTEXITCODE -ne 0) { throw 'Falló el respaldo. No usar el archivo parcial como copia válida.' }
@'
import json, sys, zipfile
from pathlib import Path
archive = Path(sys.argv[1])
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None, 'Archivo ZIP dañado'
    assert {'manifest.json', 'dump.sql'} <= set(z.namelist()), 'Respaldo incompleto'
    assert z.getinfo('dump.sql').file_size > 0, 'Base vacía'
    assert any(n.startswith('filestore/') for n in z.namelist()), 'Falta el filestore'
    manifest = json.loads(z.read('manifest.json'))
    assert manifest['db_name'] == sys.argv[2], 'Base inesperada'
print('ZIP, base, manifiesto y filestore verificados.')
'@ | & $PythonPath - $archive $Database
if ($LASTEXITCODE -ne 0) { throw 'El respaldo no pasó la verificación.' }
$hash = Get-FileHash -LiteralPath $archive -Algorithm SHA256
($hash.Hash + '  ' + [System.IO.Path]::GetFileName($archive)) | Set-Content -LiteralPath ($archive + '.sha256') -Encoding ascii
Write-Output ('Respaldo verificado: ' + $archive)
Write-Output 'Guardá una copia en otro equipo o almacenamiento privado. Este script no programa tareas ni elimina respaldos.'
