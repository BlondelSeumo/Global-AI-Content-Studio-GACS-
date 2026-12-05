$State=Join-Path $PSScriptRoot '.gacs-processes.json'
if (!(Test-Path $State)) { Write-Host 'No managed processes recorded.'; return }
$remaining=@()
foreach ($entry in @(Get-Content $State -Raw | ConvertFrom-Json)) {
 $p=Get-Process -Id $entry.id -ErrorAction SilentlyContinue
 if ($p -and $p.StartTime.ToUniversalTime().Ticks.ToString() -eq $entry.started) {
  & taskkill.exe /PID $p.Id /T /F
  if ($LASTEXITCODE -ne 0) { $remaining += $entry }
 }
}
ConvertTo-Json -InputObject @($remaining) | Set-Content $State
