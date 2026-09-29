# Backend release. Workdir is the repo root. PowerShell 5 compatible (no &&).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

function Write-Log([string]$Message) {
  Write-Output $Message
}

function Read-EnvValue([string]$Name, [string]$Fallback) {
  $envFile = Join-Path $Root ".env"
  if (-not (Test-Path $envFile)) { return $Fallback }
  $line = Get-Content -Path $envFile | Where-Object { $_ -match "^$Name=" } | Select-Object -First 1
  if (-not $line) { return $Fallback }
  $value = $line.Substring($Name.Length + 1).Trim().Trim('"').Trim("'")
  if (-not $value) { return $Fallback }
  return $value
}

function Get-ServiceImage([string]$ContainerName) {
  $prev = $ErrorActionPreference
  $ErrorActionPreference = "SilentlyContinue"
  $image = & docker inspect --format "{{.Config.Image}}" $ContainerName 2>$null
  $code = $LASTEXITCODE
  $ErrorActionPreference = $prev
  if ($code -ne 0 -or -not $image) { return "" }
  return ("$image").Trim()
}

$projectLine = & docker compose config | Select-String -Pattern "^name:" | Select-Object -First 1
$project = "erp"
if ($projectLine) {
  $project = ($projectLine.ToString() -replace "^name:\s*", "").Trim()
  if (-not $project) { $project = "erp" }
}

$backendImage = Get-ServiceImage "erp-backend"
$workerImage = Get-ServiceImage "erp-worker"
$schedulerImage = Get-ServiceImage "erp-scheduler"
$script:Migrated = $false
$script:StartedNew = $false
$script:BackupFile = ""
$script:DbUser = Read-EnvValue "DB_USER" "erp_user"
$script:DbName = Read-EnvValue "DB_NAME" "erp"

function Save-Rollback([string]$Service) {
  $id = (& docker compose images -q $Service | Select-Object -First 1)
  if ($id) {
    & docker tag $id "${project}-${Service}:rollback"
    if ($LASTEXITCODE -eq 0) { Write-Log "tagged ${project}-${Service}:rollback" }
  }
}

function Restore-Image([string]$Service, [string]$Image) {
  if (-not $Image) { return }
  & docker image inspect "${project}-${Service}:rollback" 1>$null 2>$null
  if ($LASTEXITCODE -ne 0) { return }
  & docker tag "${project}-${Service}:rollback" $Image
  Write-Log "restored $Image"
}

function Restore-All {
  Restore-Image "backend" $backendImage
  Restore-Image "worker" $workerImage
  Restore-Image "scheduler" $schedulerImage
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

function Remove-OldBackups {
  $files = Get-ChildItem -Path (Join-Path $Root "backups") -Filter "pre-release-*.dump" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending
  if ($files.Count -gt 10) {
    $files | Select-Object -Skip 10 | ForEach-Object {
      Remove-Item $_.FullName -Force
      Write-Log "removed old backup $($_.Name)"
    }
  }
}

function Fail-Release([string]$Code) {
  Write-Log "RELEASE_ERROR=$Code"
  Restore-All
  if ($script:Migrated -and $script:BackupFile) {
    Write-Log "database restore (manual): docker compose exec -T db pg_restore -U $($script:DbUser) -d $($script:DbName) --clean --if-exists < $($script:BackupFile)"
  }
  if ($script:StartedNew) {
    & docker compose up -d --no-build backend worker scheduler
  }
  exit 1
}

Write-Log "step 1 tag current images for rollback"
Save-Rollback "backend"
Save-Rollback "worker"
Save-Rollback "scheduler"

Write-Log "step 2 build backend worker scheduler"
& docker compose build backend worker scheduler
if ($LASTEXITCODE -ne 0) { Fail-Release "RELEASE_BUILD_FAILED" }

Write-Log "step 3 check migrations"
& docker compose run --rm --no-deps --entrypoint python backend manage.py migrate --check
$pending = ($LASTEXITCODE -ne 0)
if (-not $pending) {
  Write-Log "无待执行迁移"
} else {
  $plan = & docker compose run --rm --no-deps --entrypoint python backend manage.py showmigrations --plan 2>&1
  $plan | ForEach-Object { Write-Log "$_" }
  $names = @()
  foreach ($line in $plan) {
    $text = "$line"
    if ($text -match "^\[ \][\s]*(.+)$") { $names += $Matches[1].Trim() }
  }
  Write-Log ("RELEASE_MIGRATIONS=" + ($names -join ","))
}

if ($pending) {
  Write-Log "step 4 backup database then migrate (values of DB_USER and DB_NAME come from .env; password is not printed)"
  New-Item -ItemType Directory -Force -Path (Join-Path $Root "backups") | Out-Null
  $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
  $script:BackupFile = Join-Path "backups" "pre-release-$stamp.dump"
  $backupPath = Join-Path $Root $script:BackupFile
  cmd /c "docker compose exec -T db pg_dump -Fc -U $($script:DbUser) $($script:DbName) > `"$backupPath`""
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $backupPath) -or (Get-Item $backupPath).Length -lt 1) {
    if (Test-Path $backupPath) { Remove-Item $backupPath -Force }
    Fail-Release "RELEASE_BACKUP_FAILED"
  }
  Write-Log "RELEASE_BACKUP=$($script:BackupFile)"
  Remove-OldBackups
  & docker compose run --rm --no-deps --entrypoint python backend manage.py migrate --noinput
  $script:Migrated = $true
  if ($LASTEXITCODE -ne 0) { Fail-Release "RELEASE_MIGRATE_FAILED" }
} else {
  Write-Log "step 4 skipped, no pending migrations"
}

Write-Log "step 5 start backend worker scheduler"
$script:StartedNew = $true
& docker compose up -d backend worker scheduler
if ($LASTEXITCODE -ne 0) { Fail-Release "RELEASE_UP_FAILED" }

try {
  Wait-Healthy "backend" 180
} catch {
  Fail-Release "RELEASE_HEALTH_TIMEOUT"
}

Write-Log "backend release succeeded"
exit 0
