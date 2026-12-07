<#
.SYNOPSIS
  Check whether this computer is ready to run EduToon AI. Reads only: installs nothing,
  downloads nothing, starts and stops nothing.

.DESCRIPTION
  Prints one line per check: PASS, WARN (works, with a limit) or FAIL (must be fixed first).
  Exit code 1 when anything FAILs. Secrets in the .env files are never printed.

    powershell -ExecutionPolicy Bypass -File scripts\check-laptop.ps1
#>
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$script:failures = 0
$script:warnings = 0

function Write-Check([string]$State, [string]$Name, [string]$Detail) {
  $colour = switch ($State) { 'PASS' { 'Green' } 'WARN' { 'Yellow' } 'FAIL' { 'Red' } default { 'Gray' } }
  if ($State -eq 'FAIL') { $script:failures++ }
  if ($State -eq 'WARN') { $script:warnings++ }
  Write-Host ('{0,-5} {1,-26} {2}' -f $State, $Name, $Detail) -ForegroundColor $colour
}

function Read-EnvFile([string]$Path) {
  $values = @{}
  if (Test-Path $Path) {
    foreach ($line in Get-Content $Path -Encoding UTF8) {
      if ($line -match '^\s*([A-Z0-9_]+)\s*=(.*)$') { $values[$Matches[1]] = $Matches[2].Trim() }
    }
  }
  return $values
}

function Get-Version([string]$Command, [string[]]$Arguments) {
  if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) { return $null }
  return (& $Command @Arguments 2>$null | Select-Object -First 1)
}

Write-Host "EduToon AI laptop check - $root"
Write-Host ''

# --- hardware ---------------------------------------------------------------
$os = Get-CimInstance Win32_OperatingSystem
Write-Check 'INFO' 'Windows' "$($os.Caption) build $($os.BuildNumber)"
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$state = if ($cpu.NumberOfLogicalProcessors -ge 8) { 'PASS' } else { 'WARN' }
Write-Check $state 'Processor' "$($cpu.Name.Trim()), $($cpu.NumberOfLogicalProcessors) threads (8 or more advised)"
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
$state = if ($ramGb -ge 15) { 'PASS' } elseif ($ramGb -ge 11) { 'WARN' } else { 'FAIL' }
Write-Check $state 'Memory' "$ramGb GB installed (16 GB tested; below 16 GB the local 7B model is not verified)"
$freeRamGb = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
$state = if ($freeRamGb -ge 4) { 'PASS' } else { 'WARN' }
Write-Check $state 'Memory free now' "$freeRamGb GB (close other heavy programs before generating a video)"
$drive = (Get-Item $root).PSDrive
$freeGb = [math]::Round($drive.Free / 1GB, 1)
$state = if ($freeGb -ge 25) { 'PASS' } elseif ($freeGb -ge 8) { 'WARN' } else { 'FAIL' }
Write-Check $state "Free disk ($($drive.Name):)" "$freeGb GB (25 GB advised; Windows swap alone can grow by 20 GB during generation)"
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  $gpu = & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null | Select-Object -First 1
  Write-Check 'PASS' 'GPU' "$gpu (speeds up the local language model)"
} else {
  Write-Check 'WARN' 'GPU' 'No NVIDIA GPU: the local language model runs on the processor, several times slower'
}

# --- programs ---------------------------------------------------------------
foreach ($tool in @(
    @{ n = 'Git'; c = 'git'; a = @('--version') },
    @{ n = 'uv (Python manager)'; c = 'uv'; a = @('--version') },
    @{ n = 'Docker'; c = 'docker'; a = @('--version') })) {
  $v = Get-Version $tool.c $tool.a
  if ($v) { Write-Check 'PASS' $tool.n $v } else { Write-Check 'FAIL' $tool.n 'not found on PATH' }
}
$node = Get-Version 'node' @('--version')
if (-not $node) { Write-Check 'FAIL' 'Node.js' 'not found; version 22 or newer is required' }
elseif ([int]($node -replace '^v(\d+).*', '$1') -lt 22) { Write-Check 'FAIL' 'Node.js' "$node; version 22 or newer is required" }
else { Write-Check 'PASS' 'Node.js' $node }
$pnpm = Get-Version 'pnpm.cmd' @('--version')
if ($pnpm) { Write-Check 'PASS' 'pnpm' $pnpm } else { Write-Check 'FAIL' 'pnpm' 'not found (run: corepack enable)' }
if (Get-Command docker -ErrorAction SilentlyContinue) {
  & docker info *> $null
  if ($LASTEXITCODE -eq 0) { Write-Check 'PASS' 'Docker engine' 'running' }
  else { Write-Check 'WARN' 'Docker engine' 'not running: open Docker Desktop (the start script also tries)' }
}
foreach ($name in 'ffmpeg', 'ffprobe') {
  $v = Get-Version $name @('-version')
  if ($v) { Write-Check 'PASS' $name (($v -split ' Copyright')[0]) } else { Write-Check 'FAIL' $name 'not found on PATH' }
}
if (Get-Command ffmpeg -ErrorAction SilentlyContinue) {
  if ((& ffmpeg -hide_banner -encoders 2>$null) -match 'libx264') { Write-Check 'PASS' 'FFmpeg H.264 encoder' 'libx264 present' }
  else { Write-Check 'FAIL' 'FFmpeg H.264 encoder' 'this FFmpeg build has no libx264' }
}

# --- project configuration --------------------------------------------------
$apiEnvPath = Join-Path $root 'apps\api\.env'
$webEnvPath = Join-Path $root 'apps\web\.env.local'
$api = Read-EnvFile $apiEnvPath
$web = Read-EnvFile $webEnvPath
if ($api.Count) { Write-Check 'PASS' 'API settings' 'apps\api\.env present' } else { Write-Check 'FAIL' 'API settings' 'apps\api\.env missing (copy .env.example and fill it in)' }
if ($web.Count) { Write-Check 'PASS' 'Web settings' 'apps\web\.env.local present' } else { Write-Check 'FAIL' 'Web settings' 'apps\web\.env.local missing (copy apps\web\.env.local.example)' }
$apiMode = if ($api['AUTH_MODE']) { $api['AUTH_MODE'] } else { 'anonymous' }
$webMode = if ($web['NEXT_PUBLIC_AUTH_MODE']) { $web['NEXT_PUBLIC_AUTH_MODE'] } else { 'anonymous' }
if ($apiMode -ne $webMode) { Write-Check 'FAIL' 'Sign-in mode' "API says '$apiMode', web says '$webMode'; they must match" }
elseif ($apiMode -eq 'anonymous') { Write-Check 'WARN' 'Sign-in mode' 'no sign-in: for one person on this computer only (company use needs AUTH_MODE=clerk)' }
else { Write-Check 'PASS' 'Sign-in mode' 'Clerk sign-in (invited users only)' }
if (Test-Path (Join-Path $root 'node_modules')) { Write-Check 'PASS' 'Web packages' 'installed' } else { Write-Check 'FAIL' 'Web packages' 'run: pnpm install' }
if (Test-Path (Join-Path $root 'apps\api\.venv')) { Write-Check 'PASS' 'Python packages' 'installed' } else { Write-Check 'FAIL' 'Python packages' 'in apps\api run: uv sync' }

# --- voices -----------------------------------------------------------------
$voices = if ($api['PIPER_VOICES_DIR']) { $api['PIPER_VOICES_DIR'] } else { 'var/piper-voices' }
if (-not [IO.Path]::IsPathRooted($voices)) { $voices = Join-Path $root (Join-Path 'apps\api' $voices) }
$wanted = @(
  @{ n = 'Voice British English'; id = $(if ($api['PIPER_VOICE_EN_GB']) { $api['PIPER_VOICE_EN_GB'] } else { 'en_GB-cori-medium' }) },
  @{ n = 'Voice Indian English'; id = $(if ($api['PIPER_VOICE_EN_IN']) { $api['PIPER_VOICE_EN_IN'] } else { 'en_IN-navgurukul_spicor-medium' }) })
foreach ($voice in $wanted) {
  $model = Join-Path $voices "$($voice.id).onnx"
  if ((Test-Path $model) -and (Test-Path "$model.json")) { Write-Check 'PASS' $voice.n $voice.id }
  else { Write-Check 'FAIL' $voice.n "$($voice.id) missing: in apps\api run: uv run python scripts/download_piper_voices.py (about 60 MB a voice)" }
}

# --- local AI models --------------------------------------------------------
if ($api['AI_BACKEND'] -eq 'local') {
  $base = if ($api['OLLAMA_BASE_URL']) { $api['OLLAMA_BASE_URL'] } else { 'http://localhost:11434' }
  try {
    $installed = @((Invoke-RestMethod -Uri "$base/api/tags" -TimeoutSec 10).models | ForEach-Object { $_.name })
    Write-Check 'PASS' 'Ollama' "answering at $base"
    $models = @($api['LLM_MODEL'], $api['SCRIPT_LLM_MODEL'], $api['EMBEDDING_MODEL'], $api['SUPPORT_CHECK_LLM_MODEL']) |
      Where-Object { $_ } | Sort-Object -Unique
    foreach ($model in $models) {
      if (($installed -contains $model) -or ($installed -contains "${model}:latest")) { Write-Check 'PASS' 'AI model' $model }
      else { Write-Check 'FAIL' 'AI model' "$model missing: ollama pull $model (several GB)" }
    }
  } catch {
    Write-Check 'FAIL' 'Ollama' "not answering at $base (install Ollama and start it)"
  }
} else {
  Write-Check 'WARN' 'AI backend' 'cloud: needs company API keys in apps\api\.env and is billed by the provider'
}

# --- network ----------------------------------------------------------------
$listening = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue
foreach ($port in 5433, 6379, 9000, 9001, 8000, 3000) {
  $open = @($listening | Where-Object { $_.LocalPort -eq $port -and $_.LocalAddress -in '0.0.0.0', '::' })
  if ($open.Count) { Write-Check 'FAIL' "Port $port" 'reachable from the network; it must listen on this computer only' }
  elseif ($listening | Where-Object { $_.LocalPort -eq $port }) { Write-Check 'PASS' "Port $port" 'in use, this computer only' }
  else { Write-Check 'INFO' "Port $port" 'free (nothing started on it)' }
}
try {
  $health = Invoke-RestMethod -Uri 'http://localhost:8000/health' -TimeoutSec 5
  $state = if ($health.status -eq 'ok' -and $health.worker -eq 'ok') { 'PASS' } else { 'WARN' }
  Write-Check $state 'Application health' "status=$($health.status) database=$($health.database) redis=$($health.redis) storage=$($health.storage) worker=$($health.worker)"
} catch {
  Write-Check 'INFO' 'Application health' 'API not running (start it with scripts\start-edutoon.ps1)'
}

Write-Host ''
Write-Host "$($script:failures) to fix, $($script:warnings) warnings."
if ($script:failures) { exit 1 }
exit 0
