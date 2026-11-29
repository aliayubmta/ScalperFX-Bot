<#
  Registers Exness AI Forex & Gold Scalper VPS Supervisor as a Windows Scheduled Task
  so trading recovers automatically on VPS reboot or power events.
#>
param(
    [string]$TaskName = "ExnessAIForexScalperVPS"
)

$ScriptPath = Join-Path $PSScriptRoot "Start_Exness_VPS.ps1"
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`""
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 3650)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -RunLevel Highest -Force
Write-Host "Registered Windows Scheduled Task '$TaskName' for 24/7 VPS auto-startup."
