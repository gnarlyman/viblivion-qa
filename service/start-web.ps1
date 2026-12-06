<#
.SYNOPSIS
  Single-instance launcher for the viblivion-qa background WebUI server (port 8770).
#>
param(
  [switch]$Restart,
  [switch]$Wait,
  [switch]$Direct,
  [switch]$WithWorker,
  [string]$TaskName = 'viblivion-qa-web'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "Python venv not found at $py. Run 'uv sync' first." }

$cfgJson = @'
import json
from vibqa.config import load_config
cfg = load_config()
print(json.dumps({"artifacts_root": str(cfg.artifacts_root), "web_port": cfg.web_port}))
'@ | & $py -
$cfgObj = $cfgJson | ConvertFrom-Json

$port = if ($env:VIBQA_PORT) { [int]$env:VIBQA_PORT } else { [int]$cfgObj.web_port }
$artRoot = if ($env:VIBQA_HOME) { $env:VIBQA_HOME } else { [string]$cfgObj.artifacts_root }

$logDir = Join-Path $artRoot 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$pidf = Join-Path $logDir 'web.pid'
$logOut = Join-Path $logDir 'web.log'
$logErr = Join-Path $logDir 'web.err'

function Get-WebPid {
  $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($c) { [int]$c.OwningProcess } else { 0 }
}

function Start-WebProcess {
  $workerTask = Get-ScheduledTask -TaskName 'viblivion-qa-worker' -ErrorAction SilentlyContinue
  $argsList = @('-m', 'vibqa', 'serve', '--port', "$port")
  if (-not $WithWorker -and $workerTask) {
    $argsList += '--no-worker'
  }
  $p = Start-Process -FilePath $py -ArgumentList $argsList `
    -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput $logOut -RedirectStandardError $logErr
  $sp = 0
  for ($i = 0; $i -lt 20; $i++) {
    $sp = Get-WebPid
    if ($sp -or $p.HasExited) { break }
    Start-Sleep -Milliseconds 500
  }
  $recPid = if ($sp) { $sp } else { $p.Id }
  $recPid | Set-Content $pidf
  return [pscustomobject]@{ Proc = $p; ListenPid = $sp; RecordPid = $recPid }
}

$old = Get-WebPid

if ($Wait) {
  if ($old) {
    "viblivion-qa web already running (pid $old): http://127.0.0.1:$port/"
    exit 0
  }
  $res = Start-WebProcess
  $res.Proc.WaitForExit()
  exit $res.Proc.ExitCode
}

if (-not $Direct) {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task) {
    if ($old -and -not $Restart) {
      "viblivion-qa web already running via task '$TaskName' (pid $old): http://127.0.0.1:$port/"
      exit 0
    }
    if ($Restart) {
      Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
      if ($old) { Stop-Process -Id $old -Force -ErrorAction SilentlyContinue }
      for ($i = 0; $i -lt 20; $i++) {
        $still = Get-WebPid
        $tState = (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue).State
        if (-not $still -and $tState -ne 'Running') { break }
        if ($still) { Stop-Process -Id $still -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Milliseconds 500
      }
      if (Get-WebPid) { Write-Error "Port $port is still in use"; exit 1 }
    }
    Enable-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue | Out-Null
    Start-ScheduledTask -TaskName $TaskName
    $sp = 0
    for ($i = 0; $i -lt 30; $i++) {
      $sp = Get-WebPid
      if ($sp) { break }
      Start-Sleep -Milliseconds 500
    }
    if (-not $sp) {
      if (Test-Path $logErr) { Get-Content $logErr -Tail 25 | Write-Error }
      Write-Error "viblivion-qa web failed to listen on port $port via task '$TaskName'"
      exit 1
    }
    $sp | Set-Content $pidf
    "viblivion-qa web started via task '$TaskName' (pid $sp): http://127.0.0.1:$port/"
    exit 0
  }
}

if ($old -and -not $Restart) {
  "viblivion-qa web already running (pid $old): http://127.0.0.1:$port/"
  exit 0
}
if ($old) {
  Stop-Process -Id $old -Force -ErrorAction SilentlyContinue
  for ($i = 0; $i -lt 10 -and (Get-WebPid); $i++) { Start-Sleep 1 }
}
if (Get-WebPid) { Write-Error "Port $port is still in use"; exit 1 }
$res = Start-WebProcess
"viblivion-qa web started (pid $($res.RecordPid)): http://127.0.0.1:$port/"
