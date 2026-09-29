# Host-side release agent for Windows. Workdir is the repo root.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
$logDir = Join-Path $Root "logs\release"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
Write-Host "release agent watching $Root"

function Get-ClaimText {
  $output = & docker compose exec -T backend python manage.py release_agent_claim 2>$null
  if ($LASTEXITCODE -ne 0) { return "" }
  return (($output | Out-String).Trim())
}

function Send-Report {
  param(
    [int]$JobId,
    [string]$LogFile,
    [ref]$Offset,
    [string]$Status,
    [int]$Tries,
    [string]$ErrorCode,
    [string]$Migrations,
    [string]$BackupFile
  )
  for ($attempt = 0; $attempt -lt $Tries; $attempt++) {
    $chunk = ""
    $newOffset = $Offset.Value
    if (Test-Path $LogFile) {
      $bytes = [System.IO.File]::ReadAllBytes($LogFile)
      if ($bytes.Length -gt $Offset.Value) {
        $slice = New-Object byte[] ($bytes.Length - $Offset.Value)
        [Array]::Copy($bytes, $Offset.Value, $slice, 0, $slice.Length)
        $chunk = [System.Text.Encoding]::UTF8.GetString($slice)
        $newOffset = $bytes.Length
      }
    }
    $argList = @(
      "exec", "-T", "backend", "python", "manage.py", "release_agent_report",
      "--job", "$JobId", "--status", $Status
    )
    if ($ErrorCode) { $argList += @("--error-code", $ErrorCode) }
    if ($Migrations) { $argList += @("--migrations", $Migrations) }
    if ($BackupFile) { $argList += @("--backup-file", $BackupFile) }
    $chunk | & docker compose @argList
    if ($LASTEXITCODE -eq 0) {
      $Offset.Value = $newOffset
      return $true
    }
    if ($Tries -le 1) { return $false }
    Start-Sleep -Seconds 10
  }
  return $false
}

function Invoke-LoggedScript {
  param(
    [string]$ScriptPath,
    [string]$LogFile,
    [int]$JobId,
    [ref]$Offset
  )
  $cmdLine = "powershell.exe -NoProfile -File `"$ScriptPath`" >> `"$LogFile`" 2>&1"
  $proc = Start-Process -FilePath "cmd.exe" -ArgumentList @("/c", $cmdLine) -PassThru -WindowStyle Hidden
  while (-not $proc.HasExited) {
    Start-Sleep -Seconds 5
    Publish-Stats
    Send-Report -JobId $JobId -LogFile $LogFile -Offset $Offset -Status "running" -Tries 1 -ErrorCode "" -Migrations "" -BackupFile "" | Out-Null
  }
  $proc.WaitForExit()
  Send-Report -JobId $JobId -LogFile $LogFile -Offset $Offset -Status "running" -Tries 1 -ErrorCode "" -Migrations "" -BackupFile "" | Out-Null
  return $proc.ExitCode
}

$script:LastStats = [datetime]::MinValue
function Publish-Stats {
  if (((Get-Date) - $script:LastStats).TotalSeconds -lt 60) { return }
  $script:LastStats = Get-Date
  $stats = & docker stats --no-stream --format "{{json .}}" 2>$null
  if ($LASTEXITCODE -ne 0 -or -not $stats) { return }
  $stats | & docker compose exec -T backend python manage.py release_agent_metrics | Out-Null
}

function Read-Marker([string]$LogFile, [string]$Name) {
  if (-not (Test-Path $LogFile)) { return "" }
  $line = Select-String -Path $LogFile -Pattern "^$Name=(.*)$" | Select-Object -Last 1
  if (-not $line) { return "" }
  return $line.Matches[0].Groups[1].Value.Trim()
}

while ($true) {
  Publish-Stats
  $json = Get-ClaimText
  if (-not $json) {
    Start-Sleep -Seconds 10
    continue
  }
  try {
    $job = $json | ConvertFrom-Json
  } catch {
    Write-Host "unrecognized claim output: $json"
    Start-Sleep -Seconds 10
    continue
  }
  $jobId = [int]$job.id
  $target = [string]$job.target
  $logFile = Join-Path $logDir "$jobId.log"
  [System.IO.File]::WriteAllText($logFile, "")
  $offset = 0
  $offsetRef = [ref]$offset
  $code = 0
  if ($target -eq "frontend" -or $target -eq "all") {
    $code = Invoke-LoggedScript -ScriptPath (Join-Path $Root "deploy\release-frontend.ps1") -LogFile $logFile -JobId $jobId -Offset $offsetRef
  }
  if ($code -eq 0 -and ($target -eq "backend" -or $target -eq "all")) {
    $code = Invoke-LoggedScript -ScriptPath (Join-Path $Root "deploy\release-backend.ps1") -LogFile $logFile -JobId $jobId -Offset $offsetRef
  }
  if ($target -ne "frontend" -and $target -ne "backend" -and $target -ne "all") {
    Add-Content -Path $logFile -Value "RELEASE_ERROR=RELEASE_TARGET_INVALID" -Encoding UTF8
    $code = 1
  }
  $err = Read-Marker $logFile "RELEASE_ERROR"
  $mig = Read-Marker $logFile "RELEASE_MIGRATIONS"
  $backup = Read-Marker $logFile "RELEASE_BACKUP"
  if ($code -eq 0) {
    $status = "succeeded"
    $err = ""
  } else {
    $status = "failed"
    if (-not $err) { $err = "RELEASE_SCRIPT_FAILED" }
  }
  $reported = Send-Report -JobId $jobId -LogFile $logFile -Offset $offsetRef -Status $status -Tries 30 -ErrorCode $err -Migrations $mig -BackupFile $backup
  if (-not $reported) {
    Write-Host "failed to report job $jobId; log kept at $logFile"
  }
}
