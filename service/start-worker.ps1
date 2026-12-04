<#
.SYNOPSIS
  Single-instance launcher for the viblivion-qa background job worker OS process.
#>
param(
  [switch]$Restart,
  [switch]$Wait,
  [switch]$Stop
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "Python venv not found at $py. Run 'uv sync' first." }

$artRoot = if ($env:VIBQA_HOME) { $env:VIBQA_HOME } else { 'E:\ViblivionQA' }
$cfgFile = Join-Path $root 'config.toml'
if (Test-Path $cfgFile) {
  foreach ($ln in (Get-Content $cfgFile)) {
    if ($ln -match '^\s*artifacts_root\s*=\s*"([^"]+)"' -and -not $env:VIBQA_HOME) {
      $artRoot = $matches[1].Replace('\\', '\')
    }
  }
}

$logDir = Join-Path $artRoot 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$pidf = Join-Path $logDir 'worker.pid'
$logOut = Join-Path $logDir 'worker.log'
$logErr = Join-Path $logDir 'worker.err'

function Get-WorkerPid {
  if (-not (Test-Path $pidf)) { return 0 }
  $raw = (Get-Content $pidf -ErrorAction SilentlyContinue | Select-Object -First 1)
  $pidNum = 0
  if (-not [int]::TryParse($raw, [ref]$pidNum)) { return 0 }
  $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $pidNum" -ErrorAction SilentlyContinue
  if ($proc -and $proc.CommandLine -match 'vibqa\s+worker') { return $pidNum }
  return 0
}

$old = Get-WorkerPid
if ($Stop) {
  if ($old) {
    Stop-Process -Id $old -Force -ErrorAction SilentlyContinue
    Remove-Item $pidf -Force -ErrorAction SilentlyContinue
    "stopped viblivion-qa worker (pid $old)"
  } else {
    "viblivion-qa worker not running"
  }
  exit 0
}

if ($old -and -not $Restart) {
  "viblivion-qa worker already running (pid $old)"
  exit 0
}
if ($old) {
  Stop-Process -Id $old -Force -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 1
}

$p = Start-Process -FilePath $py -ArgumentList '-m', 'vibqa', 'worker' `
  -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput $logOut -RedirectStandardError $logErr
$p.Id | Set-Content $pidf

if ($Wait) {
  $p.WaitForExit()
  exit $p.ExitCode
}
"viblivion-qa worker started (pid $($p.Id))"
