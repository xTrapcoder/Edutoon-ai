<#
.SYNOPSIS
  Start the ONE canonical EduToon AI application: http://localhost:3000

.DESCRIPTION
  Docker services (Postgres 5433, Redis 6379, MinIO 9000), database migrations, the API (:8000),
  two background workers and the web app (:3000) - each started only if it is not already
  answering, so running this twice is harmless. Nothing is ever stopped or reset here.
  Logs go to .run\*.log; stop everything this script started with scripts\stop-edutoon.ps1.

  This is the normal startup. The QA launchers (apps/api/scripts/dev_qa_*.py, dev:qa web modes)
  are test tools and are not part of it.
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$run = Join-Path $root '.run'
New-Item -ItemType Directory -Force $run | Out-Null
# The logon task runs this hidden, so keep a record of what it printed (and of the error, if it stops).
try { Start-Transcript -Path (Join-Path $run 'start-edutoon.log') -Append | Out-Null } catch {}
$pidFile = Join-Path $run 'pids.json'
$started = @{}
# Windows reuses process ids, so "a process with this id exists" does not mean it is still ours: a
# recorded id counts only while that process's command line is what this script launched.
$ours = @{ api = 'edutoon\.main'; worker1 = 'edutoon\.worker'; worker2 = 'edutoon\.worker'; web = '@edutoon/web' }
function Test-Ours([string]$Name, $ProcId) {
  if (-not $ours.ContainsKey($Name)) { return $false }
  $p = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcId" -ErrorAction SilentlyContinue
  return [bool]($p -and $p.CommandLine -match $ours[$Name])
}
if (Test-Path $pidFile) {
  (Get-Content $pidFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { if (Test-Ours $_.Name $_.Value) { $started[$_.Name] = $_.Value } }
  $started | ConvertTo-Json | Set-Content $pidFile   # drops stale entries
}

function Test-Port([int]$Port) {
  $c = New-Object System.Net.Sockets.TcpClient
  try { $c.Connect('127.0.0.1', $Port); return $true } catch { return $false } finally { $c.Dispose() }
}
function Wait-Http([string]$Url, [int]$Seconds) {
  $until = (Get-Date).AddSeconds($Seconds)
  while ((Get-Date) -lt $until) {
    try { if ((Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200) { return $true } } catch {}
    Start-Sleep -Seconds 2
  }
  return $false
}
function Start-Logged([string]$Name, [string]$File, [string[]]$Arguments, [string]$Dir) {
  $log = Join-Path $run "$Name.log"
  $p = Start-Process -FilePath $File -ArgumentList $Arguments -WorkingDirectory $Dir -WindowStyle Hidden `
    -RedirectStandardOutput $log -RedirectStandardError "$log.err" -PassThru
  $script:started[$Name] = $p.Id
  $script:started | ConvertTo-Json | Set-Content $pidFile
  Write-Host "  started $Name (pid $($p.Id)) -> $log"
}

# 1. Docker
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
  Write-Host 'Starting Docker Desktop ...'
  $desktop = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe'
  if (-not (Test-Path $desktop)) { $desktop = 'C:\Program Files\Docker\Docker\Docker Desktop.exe' }
  Start-Process $desktop
  $until = (Get-Date).AddMinutes(3)
  do { Start-Sleep -Seconds 5; & docker info *> $null } while ($LASTEXITCODE -ne 0 -and (Get-Date) -lt $until)
  if ($LASTEXITCODE -ne 0) { throw 'Docker did not become ready. Open Docker Desktop and run this script again.' }
}
Write-Host 'Docker services (Postgres, Redis, MinIO) ...'
# Docker writes progress to stderr, which PowerShell would turn into an error; and the one-shot
# bucket-setup container (minio-init) exits on purpose, which `--wait` reports as a failure. So wait
# only for the three long-running services, then run the (idempotent) bucket setup on its own.
$ErrorActionPreference = 'Continue'
Push-Location $root
& docker compose up -d --wait postgres redis minio 2>&1 | Out-Null; $rc = $LASTEXITCODE
if ($rc -eq 0) { & docker compose up minio-init 2>&1 | Out-Null }
Pop-Location
$ErrorActionPreference = 'Stop'
if ($rc -ne 0) { throw 'docker compose up failed (postgres, redis, minio).' }

# 2. Database: bring it to the current version (additive; a database already there is untouched).
Write-Host 'Database migrations ...'
$ErrorActionPreference = 'Continue'
Push-Location (Join-Path $root 'apps\api'); & uv run alembic upgrade head 2>&1 | Select-Object -Last 2 | ForEach-Object { "$_" }; $rc = $LASTEXITCODE; Pop-Location
$ErrorActionPreference = 'Stop'
if ($rc -ne 0) { throw 'Database migration failed.' }

# 3. API, workers, web
$api = Join-Path $root 'apps\api'
if (Test-Port 8000) { Write-Host 'API :8000 already running.' }
else { Start-Logged 'api' 'uv' @('run', 'uvicorn', 'edutoon.main:app', '--port', '8000') $api }
# Is a worker already serving THIS database? Workers refresh a Redis heartbeat named after their
# database, so a worker for another database (e.g. edutoon_handover) is correctly not counted.
function Test-MainWorker {
  $db = (((Get-Content (Join-Path $api '.env') | Where-Object { $_ -match '^DATABASE_URL=' } | Select-Object -First 1) -replace '^DATABASE_URL=', '') -replace '\?.*$', '').Split('/')[-1]
  $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  Push-Location $root
  try { $out = & docker compose exec -T redis redis-cli exists "edutoon:worker:heartbeat:$db" 2>$null } finally { Pop-Location; $ErrorActionPreference = $prev }
  return ("$out".Trim() -eq '1')
}
foreach ($n in 1, 2) {
  if ($started.ContainsKey("worker$n") -and (Test-Ours "worker$n" $started["worker$n"])) { Write-Host "worker$n already running."; continue }
  if ($n -eq 1 -and (Test-MainWorker)) { Write-Host 'A worker for this database is already running.'; continue }
  Start-Logged "worker$n" 'uv' @('run', 'python', '-m', 'edutoon.worker') $api
}
if (Test-Port 3000) { Write-Host 'Web :3000 already running.' }
else { Start-Logged 'web' 'pnpm.cmd' @('--filter', '@edutoon/web', 'dev') $root }

Write-Host 'Waiting for the API and the web app ...'
$okApi = Wait-Http 'http://localhost:8000/health' 120
$okWeb = Wait-Http 'http://localhost:3000/dashboard' 180
Write-Host ''
Write-Host ("API  http://localhost:8000  : " + $(if ($okApi) { 'OK' } else { 'NOT ANSWERING (see .run\api.log)' }))
Write-Host ("Web  http://localhost:3000  : " + $(if ($okWeb) { 'OK' } else { 'NOT ANSWERING (see .run\web.log)' }))
Write-Host ''
Write-Host 'Open http://localhost:3000  (no sign-in; your existing projects are there).'
