# Redis (Memurai), PostgreSQL 17 və Python paketlərini quraşdırır; .env-ə bağlantı ünvanlarını yazır.
# Parol burada təsadüfi yaradılır və yalnız .env-ə yazılır (loga yazılmır).
$ErrorActionPreference = "Continue"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$log = Join-Path $dir "servis_qur_netice.txt"
function L($m) { $m | Out-File $log -Append -Encoding utf8 }
"=== $(Get-Date) ===" | Out-File $log -Encoding utf8

L "--- pip: redis celery pg8000 ---"
$pip = (& py -m pip install --disable-pip-version-check redis celery pg8000 2>&1 | Select-Object -Last 3) -join " | "
L $pip

L "--- Redis (Memurai) ---"
$r = Test-NetConnection 127.0.0.1 -Port 6379 -WarningAction SilentlyContinue
if (-not $r.TcpTestSucceeded) {
  $o = (& winget install --id Memurai.MemuraiDeveloper -e --silent --accept-package-agreements --accept-source-agreements 2>&1 | Select-Object -Last 4) -join " | "
  L $o
  Start-Sleep 5
  $r = Test-NetConnection 127.0.0.1 -Port 6379 -WarningAction SilentlyContinue
}
L ("redis 6379: " + $r.TcpTestSucceeded)

L "--- PostgreSQL 17 ---"
$envPath = Join-Path $dir ".env"
$lines = @(); if (Test-Path $envPath) { $lines = [IO.File]::ReadAllLines($envPath) }
$haveDb = $lines | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' }
$p = Test-NetConnection 127.0.0.1 -Port 5432 -WarningAction SilentlyContinue
$pw = $null
if (-not $p.TcpTestSucceeded -and -not $haveDb) {
  $pw = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
  $ov = "--mode unattended --unattendedmodeui none --superpassword $pw --serverport 5432 --enable-components server,commandlinetools"
  $o = (& winget install --id PostgreSQL.PostgreSQL.17 -e --silent --accept-package-agreements --accept-source-agreements --override $ov 2>&1 | Select-Object -Last 4) -join " | "
  L ($o -replace [regex]::Escape($pw), "***")
  Start-Sleep 10
  $p = Test-NetConnection 127.0.0.1 -Port 5432 -WarningAction SilentlyContinue
}
L ("postgres 5432: " + $p.TcpTestSucceeded)

if ($pw -and $p.TcpTestSucceeded) {
  $psql = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($psql) {
    $env:PGPASSWORD = $pw
    $c = (& $psql.FullName -h 127.0.0.1 -U postgres -c "CREATE DATABASE hackprop;" 2>&1) -join " "
    L ("createdb: " + $c)
    Remove-Item Env:\PGPASSWORD
  }
  $lines = @($lines | Where-Object { $_ -notmatch '^\s*DATABASE_URL\s*=' })
  $lines += "DATABASE_URL=postgresql://postgres:$pw@127.0.0.1:5432/hackprop"
}
if ($r.TcpTestSucceeded) {
  $lines = @($lines | Where-Object { $_ -notmatch '^\s*(REDIS_URL|CELERY_BROKER_URL|CELERY_RESULT_BACKEND)\s*=' })
  $lines += "REDIS_URL=redis://127.0.0.1:6379/0"
  $lines += "CELERY_BROKER_URL=redis://127.0.0.1:6379/1"
  $lines += "CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/2"
}
[IO.File]::WriteAllLines($envPath, $lines, (New-Object System.Text.UTF8Encoding($false)))
L ("env: DATABASE_URL=" + [bool]($lines | Where-Object { $_ -match '^DATABASE_URL=' }) + " REDIS_URL=" + [bool]($lines | Where-Object { $_ -match '^REDIS_URL=' }))
L "BITDI"
