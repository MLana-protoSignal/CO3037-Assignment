$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
docker compose up -d --build
if ($LASTEXITCODE) { throw 'Compose failed' }
