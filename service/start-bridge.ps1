<#
.SYNOPSIS
  Single-instance launcher & supervisor for the standalone multi-agent-bridge host
  service (paired with the shared local Antigravity CLI server, completely outside
  any interactive agy conversation).
#>
param(
  [switch]$Restart,
  [switch]$Wait,
  [switch]$Stop,
  [switch]$StopAgyServer,
  [switch]$Status,
  [switch]$Direct,
  [string]$TaskName = 'viblivion-qa-bridge'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "Python venv not found at $py. Run 'uv sync' first." }

$cfgJson = @'
import json
from vibqa.config import load_config
cfg = load_config()
print(json.dumps({
    "artifacts_root": str(cfg.artifacts_root),
    "repo_root": str(cfg.repo_root),
    "viblivion_repo": str(cfg.viblivion_repo),
}))
'@ | & $py -
$cfgObj = $cfgJson | ConvertFrom-Json
$artRoot = if ($env:VIBQA_HOME) { $env:VIBQA_HOME } else { [string]$cfgObj.artifacts_root }

$logDir = Join-Path $artRoot 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$supPidf = Join-Path $logDir 'bridge-supervisor.pid'
$supLog = Join-Path $logDir 'bridge-supervisor.log'
$hostPidf = Join-Path $logDir 'bridge.pid'
$logOut = Join-Path $logDir 'bridge.log'
$logErr = Join-Path $logDir 'bridge.err'

$userHome = if ($env:USERPROFILE) { $env:USERPROFILE } else { [Environment]::GetFolderPath('UserProfile') }
$hostScript = Join-Path $userHome '.gemini\config\plugins\multi-agent-bridge\scripts\antigravity-host.mjs'
$cliServerJson = Join-Path $userHome '.gemini\antigravity-cli\daemon\cli-server.json'
$bridgeStateDir = if ($env:MULTI_AGENT_BRIDGE_STATE_DIR) { $env:MULTI_AGENT_BRIDGE_STATE_DIR } else { Join-Path $userHome '.local\share\multi-agent-bridge' }
$bridgeHostJson = Join-Path $bridgeStateDir 'antigravity-host.json'

function Write-SupLog([string]$Msg) {
  $ts = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  Add-Content -Path $supLog -Value "[$ts] $Msg" -ErrorAction SilentlyContinue
}

function Resolve-NodeExe {
  $cmd = Get-Command node.exe -ErrorAction SilentlyContinue
  if ($cmd -and $cmd.Source) { return $cmd.Source }
  $fallback = 'C:\Program Files\nodejs\node.exe'
  if (Test-Path $fallback) { return $fallback }
  throw 'node.exe not found on PATH or C:\Program Files\nodejs\node.exe'
}

function Resolve-AgyExe {
  $candidates = @(
    (Join-Path $userHome 'AppData\Local\agy\bin\agy.exe'),
    (Join-Path $userHome '.gemini\bin\agy.exe')
  )
  foreach ($c in $candidates) {
    if (Test-Path $c) { return $c }
  }
  $cmd = Get-Command agy.exe -ErrorAction SilentlyContinue
  if ($cmd -and $cmd.Source) { return $cmd.Source }
  throw 'agy.exe not found in AppData\Local\agy\bin or PATH'
}

function Test-PidAlive([int]$PidNum) {
  if ($PidNum -le 0) { return $false }
  $p = Get-Process -Id $PidNum -ErrorAction SilentlyContinue
  return ($null -ne $p)
}

function Test-LocalPortListening([int]$PortNum) {
  if ($PortNum -le 0 -or $PortNum -gt 65535) { return $false }
  $tcp = New-Object System.Net.Sockets.TcpClient
  try {
    $ar = $tcp.BeginConnect('127.0.0.1', $PortNum, $null, $null)
    if (-not $ar.AsyncWaitHandle.WaitOne(250, $false)) {
      return $false
    }
    $tcp.EndConnect($ar)
    return $true
  } catch {
    return $false
  } finally {
    try { $tcp.Close() } catch {}
  }
}

function Get-CliServerState {
  if (-not (Test-Path $cliServerJson)) { return $null }
  try {
    $obj = Get-Content $cliServerJson -Raw -ErrorAction Stop | ConvertFrom-Json
    $p = [int]($obj.pid)
    $port = [int]($obj.port)
    $alive = (Test-PidAlive $p) -and (Test-LocalPortListening $port) -and (-not [string]::IsNullOrWhiteSpace([string]$obj.csrfToken))
    return [pscustomobject]@{
      Alive = $alive
      Pid = $p
      Port = $port
      Version = [string]$obj.version
      CsrfToken = [string]$obj.csrfToken
    }
  } catch {
    return $null
  }
}

function Get-BridgeHostState {
  if (-not (Test-Path $bridgeHostJson)) { return $null }
  try {
    $obj = Get-Content $bridgeHostJson -Raw -ErrorAction Stop | ConvertFrom-Json
    $p = [int]($obj.pid)
    $port = [int]($obj.port)
    $alive = (Test-PidAlive $p) -and (Test-LocalPortListening $port)
    return [pscustomobject]@{
      Alive = $alive
      Pid = $p
      Port = $port
    }
  } catch {
    return $null
  }
}

function Get-SupervisorPid {
  if (-not (Test-Path $supPidf)) { return 0 }
  $raw = (Get-Content $supPidf -ErrorAction SilentlyContinue | Select-Object -First 1)
  $pidNum = 0
  if (-not [int]::TryParse($raw, [ref]$pidNum)) { return 0 }
  if ($pidNum -eq $PID) { return 0 }
  $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $pidNum" -ErrorAction SilentlyContinue
  if ($proc -and $proc.CommandLine -match 'start-bridge\.ps1') { return $pidNum }
  return 0
}

function Stop-BridgeProcesses {
  $sup = Get-SupervisorPid
  if ($sup -and $sup -ne $PID) {
    Stop-Process -Id $sup -Force -ErrorAction SilentlyContinue
  }
  $staleSups = Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match 'start-bridge\.ps1.*-Wait' }
  foreach ($s in $staleSups) {
    Stop-Process -Id ([int]$s.ProcessId) -Force -ErrorAction SilentlyContinue
  }
  Remove-Item $supPidf -Force -ErrorAction SilentlyContinue

  if (Test-Path $hostPidf) {
    $raw = (Get-Content $hostPidf -ErrorAction SilentlyContinue | Select-Object -First 1)
    $hPid = 0
    if ([int]::TryParse($raw, [ref]$hPid) -and $hPid -gt 0) {
      Stop-Process -Id $hPid -Force -ErrorAction SilentlyContinue
    }
    Remove-Item $hostPidf -Force -ErrorAction SilentlyContinue
  }

  $staleNodes = Get-CimInstance Win32_Process -Filter "Name = 'node.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'antigravity-host\.mjs' }
  foreach ($n in $staleNodes) {
    Stop-Process -Id ([int]$n.ProcessId) -Force -ErrorAction SilentlyContinue
  }
}

if ($Status) {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  $srv = Get-CliServerState
  $hst = Get-BridgeHostState
  [pscustomobject]@{
    task_name = $TaskName
    task_state = if ($task) { [string]$task.State } else { 'NotRegistered' }
    agy_server_live = [bool]($srv -and $srv.Alive)
    agy_server_pid = if ($srv) { $srv.Pid } else { 0 }
    agy_server_port = if ($srv) { $srv.Port } else { 0 }
    bridge_host_live = [bool]($hst -and $hst.Alive)
    bridge_host_pid = if ($hst) { $hst.Pid } else { 0 }
    bridge_host_port = if ($hst) { $hst.Port } else { 0 }
  } | ConvertTo-Json
  exit 0
}

if ($Stop) {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task -and $task.State -eq 'Running') {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  }
  Stop-BridgeProcesses
  if ($StopAgyServer) {
    $agyExe = Resolve-AgyExe
    & $agyExe server stop | Out-Null
  }
  'stopped viblivion-qa multi-agent-bridge service'
  exit 0
}

if (-not (Test-Path $hostScript)) {
  throw "Staged antigravity-host.mjs not found at $hostScript. Run 'node scripts/install.mjs --antigravity' in multi-agent-bridge first."
}

$nodeExe = Resolve-NodeExe
$agyExe = Resolve-AgyExe

function Ensure-AgySharedServer {
  $srv = Get-CliServerState
  if ($srv -and $srv.Alive) { return $srv }

  $poolDir = Join-Path $artRoot 'worktrees\pool'
  $addArgs = @()
  foreach ($d in @([string]$cfgObj.repo_root, [string]$cfgObj.viblivion_repo, $poolDir)) {
    if ($d -and (Test-Path $d)) {
      $addArgs += @('--add-dir', $d)
    }
  }
  $addArgs += @('server', 'start')
  # Do not pass -Wait: PowerShell 5.1 Start-Process -Wait attaches a Job Object and blocks
  # on the detached background Go daemon (`agy server`) forever. Poll cli-server.json instead.
  Start-Process -FilePath $agyExe -ArgumentList $addArgs -WorkingDirectory $root -WindowStyle Hidden | Out-Null

  for ($i = 0; $i -lt 30; $i++) {
    $srv = Get-CliServerState
    if ($srv -and $srv.Alive) { return $srv }
    Start-Sleep -Milliseconds 500
  }
  return $null
}

if ($Wait) {
  $existingSup = Get-SupervisorPid
  if ($existingSup) {
    "viblivion-qa bridge supervisor already running (pid $existingSup)"
    exit 0
  }
  $PID | Set-Content $supPidf
  Write-SupLog "supervisor started (pid $PID)"
  try {
    while ($true) {
      $srv = Ensure-AgySharedServer
      if (-not $srv -or -not $srv.Alive) {
        Write-SupLog "waiting for shared agy server..."
        Start-Sleep -Seconds 5
        continue
      }

      $hst = Get-BridgeHostState
      if ($hst -and $hst.Alive) {
        $hst.Pid | Set-Content $hostPidf
        Start-Sleep -Seconds 10
        continue
      }

      Write-SupLog "launching antigravity-host.mjs against agy-server pid $($srv.Pid) :$($srv.Port)"
      $prevAddr = $env:ANTIGRAVITY_LS_ADDRESS
      $prevTok = $env:ANTIGRAVITY_CSRF_TOKEN
      $prevBin = $env:MULTI_AGENT_BRIDGE_ANTIGRAVITY_BIN
      try {
        $env:ANTIGRAVITY_LS_ADDRESS = "127.0.0.1:$($srv.Port)"
        $env:ANTIGRAVITY_CSRF_TOKEN = $srv.CsrfToken
        $env:MULTI_AGENT_BRIDGE_ANTIGRAVITY_BIN = $agyExe
        $p = Start-Process -FilePath $nodeExe -ArgumentList @($hostScript) `
          -WorkingDirectory $root -WindowStyle Hidden -PassThru `
          -RedirectStandardOutput $logOut -RedirectStandardError $logErr
      } finally {
        $env:ANTIGRAVITY_LS_ADDRESS = $prevAddr
        $env:ANTIGRAVITY_CSRF_TOKEN = $prevTok
        $env:MULTI_AGENT_BRIDGE_ANTIGRAVITY_BIN = $prevBin
      }

      $p.Id | Set-Content $hostPidf
      Write-SupLog "spawned antigravity-host.mjs (pid $($p.Id))"
      $p.WaitForExit()
      Write-SupLog "antigravity-host.mjs (pid $($p.Id)) exited with code $($p.ExitCode); re-evaluating in 3s"
      Start-Sleep -Seconds 3
    }
  } finally {
    Remove-Item $supPidf -Force -ErrorAction SilentlyContinue
  }
}

if (-not $Direct) {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task) {
    $curHost = Get-BridgeHostState
    $curSrv = Get-CliServerState
    if (-not $Restart -and $curHost -and $curHost.Alive -and $curSrv -and $curSrv.Alive) {
      "viblivion-qa bridge already running via task '$TaskName' (host pid $($curHost.Pid) :$($curHost.Port), agy-server pid $($curSrv.Pid) :$($curSrv.Port))"
      exit 0
    }
    if ($Restart) {
      Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
      Stop-BridgeProcesses
      Start-Sleep -Milliseconds 500
    }
    Enable-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue | Out-Null
    Start-ScheduledTask -TaskName $TaskName
    $readyHost = $null
    $readySrv = $null
    for ($i = 0; $i -lt 40; $i++) {
      $readySrv = Get-CliServerState
      $readyHost = Get-BridgeHostState
      if ($readySrv -and $readySrv.Alive -and $readyHost -and $readyHost.Alive) { break }
      Start-Sleep -Milliseconds 500
    }
    if (-not ($readyHost -and $readyHost.Alive)) {
      if (Test-Path $logErr) { Get-Content $logErr -Tail 25 | Write-Error }
      Write-Error "viblivion-qa bridge failed to register a live host via task '$TaskName'"
      exit 1
    }
    $readyHost.Pid | Set-Content $hostPidf
    "viblivion-qa bridge started via task '$TaskName' (host pid $($readyHost.Pid) :$($readyHost.Port), agy-server pid $($readySrv.Pid) :$($readySrv.Port))"
    exit 0
  }
}

if ($Restart) {
  Stop-BridgeProcesses
}
$curHost = Get-BridgeHostState
$curSrv = Get-CliServerState
if (-not $Restart -and $curHost -and $curHost.Alive -and $curSrv -and $curSrv.Alive) {
  "viblivion-qa bridge already running (host pid $($curHost.Pid) :$($curHost.Port), agy-server pid $($curSrv.Pid) :$($curSrv.Port))"
  exit 0
}
$bg = Start-Process -FilePath 'powershell.exe' `
  -ArgumentList @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', $PSCommandPath, '-Wait') `
  -WorkingDirectory $root -WindowStyle Hidden -PassThru
for ($i = 0; $i -lt 40; $i++) {
  $curSrv = Get-CliServerState
  $curHost = Get-BridgeHostState
  if ($curSrv -and $curSrv.Alive -and $curHost -and $curHost.Alive) { break }
  Start-Sleep -Milliseconds 500
}
if (-not ($curHost -and $curHost.Alive)) {
  if (Test-Path $logErr) { Get-Content $logErr -Tail 25 | Write-Error }
  Write-Error 'viblivion-qa bridge failed to start in direct mode'
  exit 1
}
"viblivion-qa bridge started (supervisor pid $($bg.Id), host pid $($curHost.Pid) :$($curHost.Port), agy-server pid $($curSrv.Pid) :$($curSrv.Port))"
