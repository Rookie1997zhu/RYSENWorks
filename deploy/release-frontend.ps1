# Frontend release. Workdir is the repo root. PowerShell 5 compatible.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

function Write-Log([string]$Message) {
  Write-Output $Message
}

function Wait-Healthy([string]$Service, [int]$TimeoutSec) {
  $deadline = (Get-Date).AddSeconds($TimeoutSec)
  do {
    $cid = (& docker compose ps -q $Service | Select-Object -First 1)
    if ($cid) {
      $status = & docker inspect --format "{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}" $cid
      if ($status -eq "healthy") {
        Write-Log "$Service healthy"
        return
      }
    }
    Start-Sleep -Seconds 3
  } while ((Get-Date) -lt $deadline)
  throw "$Service health check timed out"
}

Write-Log "build frontend"
& docker compose build frontend
if ($LASTEXITCODE -ne 0) {
  Write-Log "RELEASE_ERROR=RELEASE_BUILD_FAILED"
  exit 1
}

Write-Log "start frontend"
& docker compose up -d frontend
if ($LASTEXITCODE -ne 0) {
  Write-Log "RELEASE_ERROR=RELEASE_UP_FAILED"
  exit 1
}

try {
  Wait-Healthy "frontend" 120
} catch {
  Write-Log "RELEASE_ERROR=RELEASE_HEALTH_TIMEOUT"
  exit 1
}

Write-Log "frontend release succeeded"
exit 0
