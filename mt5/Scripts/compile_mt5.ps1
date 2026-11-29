<#
  AegisQuant MT5 - Automated MetaEditor 5 Compilation Script (Windows)
  Compiles AutonomousAIScalper.mq5 and TestSuite_AutonomousScalper.mq5 into .ex5 binaries.
#>
param(
    [string]$MetaEditorPath = "C:\Program Files\MetaTrader 5\metaeditor64.exe",
    [string]$Mt5DataFolder  = "$env:APPDATA\MetaQuotes\Terminal"
)

if (-not (Test-Path $MetaEditorPath)) {
    Write-Error "MetaEditor not found at '$MetaEditorPath'. Pass -MetaEditorPath explicitly."
    exit 1
}

$RepoRoot = Resolve-Path "$PSScriptRoot\..\.."
$EaSource = Join-Path $RepoRoot "mt5\Experts\AI_Forex_Scalper.mq5"
$TestSource = Join-Path $RepoRoot "mt5\Tests\TestSuite_AI_Forex_Scalper.mq5"
$LogEa = Join-Path $RepoRoot "logs\compile_ea.log"
$LogTest = Join-Path $RepoRoot "logs\compile_tests.log"

Write-Host "Compiling AI_Forex_Scalper.mq5..."
& $MetaEditorPath /compile:"$EaSource" /log:"$LogEa" | Out-Null
Get-Content $LogEa -ErrorAction SilentlyContinue

Write-Host "Compiling TestSuite_AI_Forex_Scalper.mq5..."
& $MetaEditorPath /compile:"$TestSource" /log:"$LogTest" | Out-Null
Get-Content $LogTest -ErrorAction SilentlyContinue

$Ex5 = Join-Path $RepoRoot "mt5\Experts\AI_Forex_Scalper.ex5"
if (Test-Path $Ex5) {
    Write-Host "SUCCESS: Compiled binary generated at $Ex5"
} else {
    Write-Warning "Check compile_ea.log for any MQL5 compiler diagnostics."
}
