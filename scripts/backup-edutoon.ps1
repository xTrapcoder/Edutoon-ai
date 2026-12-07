<#
.SYNOPSIS
  Back up EduToon AI into a new folder: database, stored files, voices and source history.

.DESCRIPTION
  Reads only; nothing in the application is changed or deleted. Docker's Postgres and MinIO must be
  running. Do not run it while a video is being generated in the database being backed up.

    powershell -ExecutionPolicy Bypass -File scripts\backup-edutoon.ps1 -Destination E:\EduToonBackups

  The destination must be storage the company has approved. It holds company data: never put it in
  a personal cloud folder. A copy on the same disk as the application does not protect against the
  loss of that disk.

  By default the stored files copied are those the chosen database refers to, each checked after
  copying (apps\api\scripts\backup_files.py). Work that is not committed to Git is saved as well.

.PARAMETER Destination     Folder to create the dated backup folder in.
.PARAMETER Database        Database to dump, and whose stored files are copied.
.PARAMETER SkipFiles       Leave out the stored PDFs, narration and videos.
.PARAMETER AllFiles        Copy every object in the four application buckets instead (not checked).
.PARAMETER IncludeSecrets  Also save apps\api\.env and apps\web\.env.local, encrypted (AES-256).
                           You are asked for a passphrase; keep it somewhere other than the backup.
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)][string]$Destination,
  [string]$Database = 'edutoon',
  [switch]$SkipFiles,
  [switch]$AllFiles,
  [switch]$IncludeSecrets
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Invoke-Native([string]$What, [scriptblock]$Command) {
  # Docker and git report progress on stderr, which must not stop the script; the exit code decides.
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try { & $Command 2>&1 | ForEach-Object { Write-Verbose "$_" } } finally { $ErrorActionPreference = $previous }
  if ($LASTEXITCODE -ne 0) { throw "$What failed (exit $LASTEXITCODE). Run again with -Verbose for details." }
}

if ($Database -notmatch '^[a-z0-9_]+$') { throw "Not a database name: $Database" }
New-Item -ItemType Directory -Force $Destination | Out-Null
$Destination = (Resolve-Path $Destination).Path
if ($env:OneDrive -and $Destination.StartsWith($env:OneDrive, [StringComparison]::OrdinalIgnoreCase)) {
  Write-Warning 'The destination is inside OneDrive. Only continue if this OneDrive is a company account.'
}
$target = Join-Path $Destination ('edutoon-backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory $target | Out-Null
Write-Host "Backing up to $target"

$problems = @()
Push-Location $root
try {
  Write-Host '  database ...'
  $inside = "/tmp/$Database-backup.dump"
  Invoke-Native 'pg_dump' { docker compose exec -T postgres pg_dump -U edutoon -d $Database -Fc -f $inside }
  Invoke-Native 'copying the dump' { docker compose cp "postgres:$inside" (Join-Path $target "$Database.dump") }
  Invoke-Native 'removing the temporary dump' { docker compose exec -T postgres rm -f $inside }

  if (-not $SkipFiles) {
    Write-Host '  stored files (PDFs, narration, videos) ...'
    $files = Join-Path $target 'files'
    New-Item -ItemType Directory $files | Out-Null
    if ($AllFiles) {
      # The storage password comes from the service's own settings inside the container.
      $copy = 'mc alias set local http://minio:9000 $MINIO_ROOT_USER $MINIO_ROOT_PASSWORD >/dev/null && ' +
        'for b in edutoon-uploads edutoon-assets edutoon-segments edutoon-outputs; do ' +
        'mkdir -p /backup/$b && mc mirror --quiet local/$b /backup/$b || exit 1; done'
      Invoke-Native 'copying stored files' {
        docker compose run --rm --no-deps -v "${files}:/backup" --entrypoint /bin/sh minio-init -c $copy
      }
    } else {
      Push-Location (Join-Path $root 'apps\api')
      try { & uv run python scripts/backup_files.py --database $Database --dest $files } finally { Pop-Location }
      if ($LASTEXITCODE -ne 0) { $problems += 'Some stored files could not be copied or checked; see files\files-manifest.json.' }
    }
  }

  Write-Host '  voices ...'
  $voices = Join-Path $root 'apps\api\var\piper-voices'
  if (Test-Path $voices) { Copy-Item $voices (Join-Path $target 'piper-voices') -Recurse }
  else { $problems += 'No voices folder found; download them again with download_piper_voices.py.' }

  Write-Host '  model and image references ...'
  # The AI models and container images are downloaded again, not copied; record exactly which.
  $references = @('# Ollama models (ollama list)')
  if (Get-Command ollama -ErrorAction SilentlyContinue) { $references += @(ollama list) }
  else { $problems += 'Ollama was not found, so the model versions are not recorded.' }
  $references += @('', '# Container images (docker compose config --images)')
  $references += @(docker compose config --images)
  $references | Set-Content (Join-Path $target 'model-and-image-references.txt') -Encoding UTF8

  Write-Host '  source history ...'
  $bundle = Join-Path $target 'source.bundle'
  Invoke-Native 'git bundle' { git bundle create $bundle --all }
  Invoke-Native 'checking the bundle' { git bundle verify $bundle }
  $dirty = git status --porcelain
  if ($dirty) {
    # Work that is not committed yet: changes as a patch, new files as copies.
    $work = Join-Path $target 'uncommitted'
    New-Item -ItemType Directory $work | Out-Null
    $patch = Join-Path $work 'changes.patch'
    Invoke-Native 'saving uncommitted changes' { git diff --binary "--output=$patch" HEAD }
    foreach ($new in @(git ls-files --others --exclude-standard)) {
      $copyTo = Join-Path (Join-Path $work 'new-files') $new
      New-Item -ItemType Directory -Force (Split-Path -Parent $copyTo) | Out-Null
      Copy-Item -LiteralPath (Join-Path $root $new) $copyTo
    }
    Write-Host "  $(@($dirty).Count) uncommitted change(s) saved in 'uncommitted' (they are not in source.bundle)."
  }

  if ($IncludeSecrets) {
    Write-Host '  settings (secrets, encrypted) ...'
    $openssl = Join-Path (Split-Path -Parent (Split-Path -Parent (Get-Command git).Source)) 'usr\bin\openssl.exe'
    if (-not (Test-Path $openssl)) { $openssl = (Get-Command openssl).Source }
    $sealed = Join-Path $target 'settings.tar.gz.enc'
    $names = @('apps/api/.env', 'apps/web/.env.local') | Where-Object { Test-Path (Join-Path $root $_) }
    $pass = if ($env:EDUTOON_BACKUP_PASSPHRASE) { '-pass env:EDUTOON_BACKUP_PASSPHRASE' } else { '' }
    # cmd, not PowerShell, joins the two programs: PowerShell would damage the binary stream.
    # The plain text is never written to the backup folder.
    cmd /c "tar -czf - $($names -join ' ') | `"$openssl`" enc -aes-256-cbc -pbkdf2 -iter 600000 -salt $pass -out `"$sealed`""
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $sealed)) { throw 'Encrypting the settings failed.' }
  }
} finally {
  Pop-Location
}

Write-Host '  checksums ...'
$manifest = Get-ChildItem $target -Recurse -File | ForEach-Object {
  '{0}  {1}' -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.FullName.Substring($target.Length + 1)
}
$manifest | Set-Content (Join-Path $target 'SHA256SUMS.txt') -Encoding UTF8
$size = [math]::Round(((Get-ChildItem $target -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
Write-Host "Written: $(@($manifest).Count) files, $size MB. Restore instructions: docs\handover\operations.md"
if (-not $IncludeSecrets) { Write-Host 'Settings files (.env) are NOT in this backup; use -IncludeSecrets to add them encrypted.' }
if ($problems) {
  $problems | ForEach-Object { Write-Warning $_ }
  exit 1
}
