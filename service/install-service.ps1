<#
.SYNOPSIS
  Register viblivion-qa background services via per-user Windows Task Scheduler
  (LogonType Interactive, never Session 0 so Vulkan/D3D9 GPU windows can run).
#>
param(
  [switch]$WithWorker,
  [switch]$NoStart,
  [switch]$Uninstall,
  [string]$WebTask = 'viblivion-qa-web',
  [string]$WorkerTask = 'viblivion-qa-worker'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$startWeb = Join-Path $PSScriptRoot 'start-web.ps1'
$startWorker = Join-Path $PSScriptRoot 'start-worker.ps1'

if (-not (Test-Path $startWeb)) { throw "start-web.ps1 not found at $startWeb" }

if ($Uninstall) {
  $names = if ($WithWorker) { @($WebTask, $WorkerTask) } else { @($WebTask) }
  foreach ($tn in $names) {
    Stop-ScheduledTask -TaskName $tn -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $tn -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$tn'"
  }
  return
}

$me = "$env:USERDOMAIN\$env:USERNAME"

function Register-InteractiveTask {
  param([string]$Name, [string]$ArgString, [string]$Description)
  $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $ArgString -WorkingDirectory $root
  $triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User $me),
    (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Days 3650))
  )
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
  $principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName $Name -Action $action -Trigger $triggers -Settings $settings -Principal $principal `
    -Description $Description -Force | Out-Null
}

Register-InteractiveTask -Name $WebTask `
  -ArgString "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$startWeb`" -Wait" `
  -Description 'viblivion-qa WebUI dashboard (0.0.0.0:8770, Interactive session).'
Write-Host "Registered interactive scheduled task '$WebTask' for $me (port 8770)"

if ($WithWorker) {
  Register-InteractiveTask -Name $WorkerTask `
    -ArgString "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$startWorker`" -Wait" `
    -Description 'viblivion-qa background QA worker (Interactive session for GPU/D3D9/Vulkan).'
  Write-Host "Registered interactive scheduled task '$WorkerTask' for $me"
}

if (-not $NoStart) {
  & $startWeb -Restart
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  if ($WithWorker) {
    Stop-ScheduledTask -TaskName $WorkerTask -ErrorAction SilentlyContinue
    & $startWorker -Stop | Out-Null
    Start-ScheduledTask -TaskName $WorkerTask
  }
}
