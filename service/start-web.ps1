<#
.SYNOPSIS
  Single-instance launcher for the viblivion-qa background WebUI server (port 8770).
#>
param(
  [switch]$Restart,
  [switch]$Wait,
  [switch]$Direct,
  [string]$TaskName = 'viblivion-qa-web'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "Python venv not found at $py. Run 'uv sync' first." }

$port = if ($env:VIBQA_PORT) { [int]$env:VIBQA_PORT } else { 8770 }
$artRoot = if ($env:VIBQA_HOME) { $env:VIBQA_HOME } else { 'E:\ViblivionQA' }
$cfgFile = Join-Path $root 'config.toml'
if (Test-Path $cfgFile) {
  $lines = Get-Content $cfgFile
  foreach ($ln in $lines) {
    if ($ln -match '^\s*artifacts_root\s*=\s*"([^"]+)"' -and -not $env:VIBQA_HOME) {
      $artRoot = $matches[1].Replace('\\', '\')
    }
    if ($ln -match '^\s*web_port\s*=\s*(\d+)' -and -not $env:VIBQA_PORT) {
      $port = [int]$matches[1]
    }
  }
}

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
  $p = Start-Process -FilePath $py -ArgumentList '-m', 'vibqa', 'serve', '--port', "$port" `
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
