# Admin icazəsiz, portativ Redis + PostgreSQL (layihə qovluğunda tools\). Bir dəfə işə salınır.
$ErrorActionPreference = "Continue"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$t = Join-Path $dir "tools"
$log = Join-Path $dir "servis_qur_netice.txt"
function L($m) { $m | Out-File $log -Append -Encoding utf8 }
"=== portativ $(Get-Date) ===" | Out-File $log -Encoding utf8

# --- Redis (tporadowski/redis 5.0.14.1, Windows build) ---
$rdir = Join-Path $t "redis"
if (-not (Test-Path (Join-Path $rdir "redis-server.exe"))) {
  Expand-Archive -Path (Join-Path $t "Redis-x64-5.0.14.1.zip") -DestinationPath $rdir -Force
}
L ("redis exe: " + (Test-Path (Join-Path $rdir "redis-server.exe")))

# --- PostgreSQL 17 (embedded-postgres Windows binarları) ---
$pgroot = Join-Path $t "pg"
if (-not (Test-Path (Join-Path $pgroot "package\native\bin\pg_ctl.exe"))) {
  New-Item -ItemType Directory -Force -Path $pgroot | Out-Null
  & tar.exe -xzf (Join-Path $t "embedded-postgres-windows-x64-17.12.0-beta.19.tgz") -C $pgroot
}
$bin = Join-Path $pgroot "package\native\bin"
L ("pg_ctl exe: " + (Test-Path (Join-Path $bin "pg_ctl.exe")))

$data = Join-Path $t "pgdata"
$envPath = Join-Path $dir ".env"
$lines = @(); if (Test-Path $envPath) { $lines = [IO.File]::ReadAllLines($envPath) }
if (-not (Test-Path (Join-Path $data "PG_VERSION"))) {
  $pw = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
  $pwf = Join-Path $t "pw.tmp"
  [IO.File]::WriteAllText($pwf, $pw)
  $o = (& (Join-Path $bin "initdb.exe") -D $data -U postgres -A scram-sha-256 --pwfile=$pwf -E UTF8 --locale=C 2>&1 | Select-Object -Last 2) -join " | "
  Remove-Item $pwf -Force
  L ("initdb: " + $o)
  $lines = @($lines | Where-Object { $_ -notmatch '^\s*DATABASE_URL\s*=' })
  $lines += "DATABASE_URL=postgresql://postgres:$pw@127.0.0.1:5432/hackprop"
  $env:HP_PGPW = $pw
}
$lines = @($lines | Where-Object { $_ -notmatch '^\s*(REDIS_URL|CELERY_BROKER_URL|CELERY_RESULT_BACKEND)\s*=' })
$lines += "REDIS_URL=redis://127.0.0.1:6379/0"
$lines += "CELERY_BROKER_URL=redis://127.0.0.1:6379/1"
[IO.File]::WriteAllLines($envPath, $lines, (New-Object System.Text.UTF8Encoding($false)))

# servisləri başlat və bazanı yarat
& (Join-Path $dir "13_SERVISLER_BASLAT.bat")
Start-Sleep 6
if ($env:HP_PGPW) {
  $c = (& py -c "import os,pg8000.native as p; c=p.Connection('postgres',password=os.environ['HP_PGPW'],host='127.0.0.1',port=5432); c.run('CREATE DATABASE hackprop'); print('db yaradildi')" 2>&1) -join " "
  L ("createdb: " + $c)
  Remove-Item Env:\HP_PGPW
}
$r = Test-NetConnection 127.0.0.1 -Port 6379 -WarningAction SilentlyContinue
$p = Test-NetConnection 127.0.0.1 -Port 5432 -WarningAction SilentlyContinue
L ("redis 6379: " + $r.TcpTestSucceeded + " | postgres 5432: " + $p.TcpTestSucceeded)
L "BITDI"
