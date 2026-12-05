<#
.SYNOPSIS
  Stop only the processes scripts\start-edutoon.ps1 started (API, workers, web). Docker is left running.
#>
$root = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $root '.run\pids.json'
if (-not (Test-Path $pidFile)) { Write-Host 'Nothing recorded as started by start-edutoon.ps1.'; exit 0 }
(Get-Content $pidFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object {
  if (Get-Process -Id $_.Value -ErrorAction SilentlyContinue) {
    & taskkill /PID $_.Value /T /F *> $null
    Write-Host "stopped $($_.Name) (pid $($_.Value))"
  }
}
Remove-Item $pidFile
