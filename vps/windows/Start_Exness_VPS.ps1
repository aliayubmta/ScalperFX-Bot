<#
  Exness AI Forex & Gold Scalper — 24/7 Windows VPS Process Supervisor
  Monitors both MetaTrader 5 terminal64.exe and the Node/Python Operations Server.
  Auto-restarts crashed processes and runs periodic SQLite backups.
#>
param(
    [string]$AppRoot   = (Resolve-Path "$PSScriptRoot\..\..").Path,
    [string]$Mt5Exe    = "C:\Program Files\MetaTrader 5\terminal64.exe",
    [string]$HealthUrl = "http://127.0.0.1:3000/api/health",
    [int]$CheckSeconds = 15
)

$LogFile = Join-Path $AppRoot "logs\vps_supervisor.log"
New-Item -ItemType Directory -Force -Path (Split-Path $LogFile) | Out-Null

function Write-Log([string]$msg) {
    $line = "$(Get-Date -Format 'yyyy-MM-ddTHH:mm:ssZ') [VPS] $msg"
    Add-Content -Path $LogFile -Value $line
    Write-Host $line
}

Write-Log "Starting Exness AI Scalper VPS Supervisor in $AppRoot"
$BackendProc = $null
$LastBackup = (Get-Date).AddHours(-7)

while ($true) {
    # 1. Ensure MetaTrader 5 Terminal is running
    if (Test-Path $Mt5Exe) {
        $mt5Running = Get-Process -Name "terminal64" -ErrorAction SilentlyContinue
        if (-not $mt5Running) {
            Write-Log "MetaTrader 5 terminal64.exe not detected. Launching MT5..."
            Start-Process -FilePath $Mt5Exe
            Start-Sleep -Seconds 8
        }
    }

    # 2. Ensure Backend + Python Engine responds on /api/health
    $healthy = $false
    try {
        $resp = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 4
        if ($resp.status -eq "OK") { $healthy = $true }
    } catch {
        $healthy = $false
    }

    if (-not $healthy) {
        Write-Log "Health check failed on $HealthUrl. Restarting Operations Server..."
        if ($BackendProc -and -not $BackendProc.HasExited) {
            Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
        }
        $BackendProc = Start-Process -FilePath "npm.cmd" -ArgumentList "run","start" -WorkingDirectory $AppRoot -PassThru
        Start-Sleep -Seconds 6
    }

    # 3. Trigger online SQLite database backup every 6 hours
    if (((Get-Date) - $LastBackup).TotalHours -ge 6) {
        try {
            Invoke-RestMethod -Uri "http://127.0.0.1:3000/api/system/backup" -Method Post -ContentType "application/json" -Body "{}" -TimeoutSec 10 | Out-Null
            $LastBackup = Get-Date
            Write-Log "Completed scheduled SQLite database backup."
        } catch {
            Write-Log "Warning: Scheduled backup call failed."
        }
    }

    Start-Sleep -Seconds $CheckSeconds
}
