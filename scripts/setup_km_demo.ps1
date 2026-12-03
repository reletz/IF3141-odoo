param(
    [ValidatePattern('^km_m[45]_[a-z0-9_]+$')]
    [string]$Database = 'km_m5_demo',
    [Security.SecureString]$Password
)

# Windows PowerShell 5 presents redirected native stderr as errors; use Docker exit codes.
$ErrorActionPreference = 'Continue'
if (-not $Password) {
    $Password = Read-Host 'Kata sandi akun demo lokal (minimal 12 karakter)' -AsSecureString
}
if ($Password.Length -lt 12) {
    throw 'Kata sandi demo harus minimal 12 karakter.'
}

Push-Location (Join-Path $PSScriptRoot '..') -ErrorAction Stop
try {
    docker compose up -d --wait db
    if ($LASTEXITCODE) { throw 'PostgreSQL gagal dimulai.' }

    $probe = @'
import os
import sys

import psycopg2

database = sys.argv[1]
settings = dict(host=os.environ["HOST"], user=os.environ["USER"], password=os.environ["PASSWORD"])
with psycopg2.connect(dbname="postgres", **settings) as conn, conn.cursor() as cr:
    cr.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
    exists = cr.fetchone()
installed = False
if exists:
    with psycopg2.connect(dbname=database, **settings) as conn, conn.cursor() as cr:
        cr.execute("SELECT to_regclass('ir_module_module')")
        if cr.fetchone()[0]:
            cr.execute("SELECT 1 FROM ir_module_module WHERE name = 'kisah_manis' AND state = 'installed'")
            installed = bool(cr.fetchone())
print("installed" if installed else "missing")
'@
    $moduleStatus = $probe | docker compose run --rm -T --entrypoint python3 web - $Database
    if ($LASTEXITCODE -or $moduleStatus -notin @('installed', 'missing')) {
        throw "Status pemasangan Kisah Manis pada $Database tidak dapat diperiksa."
    }
    if ($moduleStatus -eq 'missing') {
        docker compose run --rm -T web odoo -d $Database -i kisah_manis --stop-after-init --without-demo=all --no-http
        if ($LASTEXITCODE) { throw "Instalasi Odoo gagal pada $Database." }
    }

    $demoPlain = [Net.NetworkCredential]::new('', $Password).Password
    $demoEncoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($demoPlain))
    $loader = Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot 'load_km_demo.py') -ErrorAction Stop
    ("import base64`ndemo_password = base64.b64decode('$demoEncoded').decode('utf-8')`n" + $loader) |
        docker compose run --rm -T web odoo shell -d $Database --no-http --log-level=warn
    if ($LASTEXITCODE) { throw "Fixture demo gagal dimuat pada $Database." }
}
finally {
    Remove-Variable demoPlain, demoEncoded, loader -ErrorAction SilentlyContinue
    Pop-Location
}
