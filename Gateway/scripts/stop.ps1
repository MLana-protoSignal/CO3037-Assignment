$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
# Stop gateway first so it can request PUMP_OFF while broker and host bridge still active.
docker compose stop gateway
if ($LASTEXITCODE) { throw 'Gateway stop failed' }
docker compose stop
