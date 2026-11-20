<#
.SYNOPSIS
  Registra (o rimuove) l'attività di Windows che avvia AIconnector ogni giorno.

.DESCRIPTION
  Crea in Utilità di pianificazione l'attività "AutoApplyJobs AIconnector", che esegue
  scripts\run_aiconnector.ps1 ogni giorno all'orario scelto (default 08:00) con l'utente corrente.
  Se a quell'ora il PC è spento, l'attività parte appena possibile.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_aiconnector_task.ps1
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_aiconnector_task.ps1 -At 07:30 -Max 2
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_aiconnector_task.ps1 -Unregister
#>
[CmdletBinding()]
param(
  [string]$At = "08:00",
  [ValidateRange(1, 5)]
  [int]$Max = 3,
  [switch]$Unregister
)

$ErrorActionPreference = "Stop"
$taskName = "AutoApplyJobs AIconnector"

if ($Unregister) {
  Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "Attività '$taskName' rimossa."
  exit 0
}

$runner = Join-Path $PSScriptRoot "run_aiconnector.ps1"
$projectRoot = Split-Path -Parent $PSScriptRoot
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runner`" -Max $Max" `
  -WorkingDirectory $projectRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries `
  -AllowStartIfOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
# Runs as the signed-in user so Claude Code can use that user's login.
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings `
  -Principal $principal -Description "Trova offerte e prepara cover letter con Claude Code (AIconnector)." -Force | Out-Null
Write-Host "Attività '$taskName' registrata: ogni giorno alle $At, massimo $Max offerte."
Write-Host "Prova subito con: Start-ScheduledTask -TaskName '$taskName'"
