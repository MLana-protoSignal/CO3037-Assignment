$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (!(Test-Path '.venv\Scripts\python.exe')) { py -3.12 -m venv .venv; if ($LASTEXITCODE) { throw 'Python 3.12 venv failed' } }
& '.venv\Scripts\python.exe' -m pip install -r requirements-host.txt
if ($LASTEXITCODE) { throw 'pip failed' }
& '.venv\Scripts\python.exe' scripts/setup.py
if ($LASTEXITCODE) { throw 'TLS setup failed' }
docker compose config --quiet
if ($LASTEXITCODE) { throw 'Compose config failed; start Docker Desktop first' }
Write-Host 'Setup complete. Follow README for initial ThingsBoard database installation.'
