# Buferdəki ElevenLabs açarını .env faylına yazır (açar heç yerdə göstərilmir), sonra buferi təmizləyir.
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$envPath = Join-Path $dir ".env"
$out = Join-Path $dir "acar_netice.txt"
try {
  $tmp = Join-Path $dir "el_key.tmp"
  if (Test-Path $tmp) { $k = [IO.File]::ReadAllText($tmp); Remove-Item $tmp -Force } else { $k = (Get-Clipboard -Raw) }
  if ($k) { $k = $k.Trim() }
  if (-not ($k -match '^sk_[A-Za-z0-9]{30,}$')) { "XETA: buferde ElevenLabs acari yoxdur (sk_ ile baslamir)" | Out-File $out -Encoding utf8; exit }
  $lines = @()
  if (Test-Path $envPath) { $lines = [IO.File]::ReadAllLines($envPath) }
  $lines = @($lines | Where-Object { $_ -notmatch '^\s*ELEVENLABS_API_KEY\s*=' })
  $lines += "ELEVENLABS_API_KEY=$k"
  [IO.File]::WriteAllLines($envPath, $lines, (New-Object System.Text.UTF8Encoding($false)))
  Set-Clipboard -Value " "
  "OK: acar .env faylina yazildi (uzunluq $($k.Length)), bufer temizlendi" | Out-File $out -Encoding utf8
} catch { "XETA: $($_.Exception.Message)" | Out-File $out -Encoding utf8 }
