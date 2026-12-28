<#
.SYNOPSIS
  Register viblivion-qa background services via per-user Windows Task Scheduler
  (LogonType Interactive, never Session 0 so Vulkan/D3D9 GPU windows can run).
#>
param(
  [switch]$WithWorker,
  [switch]$WithChat,
  [switch]$WithBridge,
  [switch]$NoStart,
  [switch]$Uninstall,
  [string]$WebTask = 'viblivion-qa-web',
  [string]$ChatTask = 'viblivion-qa-chat',
  [string]$WorkerTask = 'viblivion-qa-worker',
  [string]$BridgeTask = 'viblivion-qa-bridge'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$startWeb = Join-Path $PSScriptRoot 'start-web.ps1'
$startWorker = Join-Path $PSScriptRoot 'start-worker.ps1'
$startBridge = Join-Path $PSScriptRoot 'start-bridge.ps1'

if (-not (Test-Path $startWeb)) { throw "start-web.ps1 not found at $startWeb" }

if ($Uninstall) {
  $names = @($WebTask)
  if ($WithChat) { $names += $ChatTask }
  if ($WithWorker) { $names += $WorkerTask }
  if ($WithBridge) { $names += $BridgeTask }
  foreach ($tn in $names) {
    Stop-ScheduledTask -TaskName $tn -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $tn -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$tn'"
  }
  return
}

if ($WithChat -and -not $NoStart) {
  $py = Join-Path $root '.venv\Scripts\python.exe'
  Push-Location $root
  try {
    $port = & $py -c 'from vibqa.config import load_config; print(load_config().web_port)'
    if ($LASTEXITCODE -ne 0) { throw 'Failed to determine the configured WebUI port.' }
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
      $overview = Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/api/ops/overview" -f $port) -TimeoutSec 15
      if (-not $overview.chat_service -and ($overview.leads | Where-Object { $_.status -eq 'running' })) {
        throw 'The current WebUI still owns active chats. Wait until the leads finish before migrating.'
      }
    }
  } finally { Pop-Location }
}

$me = "$env:USERDOMAIN\$env:USERNAME"

function Register-InteractiveTask {
  param([string]$Name, [string]$ArgString, [string]$Description, [string]$Executable = 'powershell.exe')
  $action = New-ScheduledTaskAction -Execute $Executable -Argument $ArgString -WorkingDirectory $root
  # At logon only. Never add a repeating trigger: each run of the task starts a
  # powershell.exe that flashes a console window on the user's desktop.
  $triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User $me)
  )
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
  $principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName $Name -Action $action -Trigger $triggers -Settings $settings -Principal $principal `
    -Description $Description -Force | Out-Null
}

Register-InteractiveTask -Name $WebTask `
  -ArgString "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$startWeb`" -Wait" `
  -Description 'viblivion-qa WebUI dashboard (Interactive session).'
Write-Host "Registered interactive scheduled task '$WebTask' for $me (port 8770)"

if ($WithChat) {
  $pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
  Register-InteractiveTask -Name $ChatTask -Executable $pythonw -ArgString '-m vibqa.ops.chat_service' -Description 'Persistent Ops chat service'
  if (-not $NoStart) { Start-ScheduledTask -TaskName $ChatTask }
}

if ($WithWorker) {
  Register-InteractiveTask -Name $WorkerTask `
    -ArgString "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$startWorker`" -Wait" `
    -Description 'viblivion-qa background QA worker (Interactive session for GPU/D3D9/Vulkan).'
  Write-Host "Registered interactive scheduled task '$WorkerTask' for $me"
}

if ($WithBridge) {
  if (-not (Test-Path $startBridge)) { throw "start-bridge.ps1 not found at $startBridge" }
  Register-InteractiveTask -Name $BridgeTask `
    -ArgString "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$startBridge`" -Wait" `
    -Description 'viblivion-qa standalone multi-agent-bridge host & shared Antigravity server supervisor.'
  Write-Host "Registered interactive scheduled task '$BridgeTask' for $me"
}

if (-not $NoStart) {
  & $startWeb -Restart
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  if ($WithWorker) {
    Stop-ScheduledTask -TaskName $WorkerTask -ErrorAction SilentlyContinue
    & $startWorker -Stop | Out-Null
    Start-ScheduledTask -TaskName $WorkerTask
  }
  if ($WithBridge) {
    & $startBridge -Restart -TaskName $BridgeTask
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  }
}
