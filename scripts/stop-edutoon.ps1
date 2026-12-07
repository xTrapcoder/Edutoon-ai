<#
.SYNOPSIS
  Stop only the processes scripts\start-edutoon.ps1 started (API, workers, web). Docker is left running.
#>
$root = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $root '.run\pids.json'
if (-not (Test-Path $pidFile)) { Write-Host 'Nothing recorded as started by start-edutoon.ps1.'; exit 0 }
# A recorded id is stopped only while that process's command line is still what start-edutoon.ps1
# launched: Windows reuses process ids, so an id that now belongs to something else is left alone.
$ours = @{ api = 'edutoon\.main'; worker1 = 'edutoon\.worker'; worker2 = 'edutoon\.worker'; web = '@edutoon/web' }
(Get-Content $pidFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object {
  $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.Value)" -ErrorAction SilentlyContinue
  if ($p -and $ours.ContainsKey($_.Name) -and $p.CommandLine -match $ours[$_.Name]) {
    & taskkill /PID $_.Value /T /F *> $null
    Write-Host "stopped $($_.Name) (pid $($_.Value))"
  } elseif ($p) {
    Write-Host "left alone $($_.Name): pid $($_.Value) is no longer an EduToon process"
  }
}
Remove-Item $pidFile
