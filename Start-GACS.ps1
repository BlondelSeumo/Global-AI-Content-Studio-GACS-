$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$State = Join-Path $Root '.gacs-processes.json'
$Logs = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force $Logs | Out-Null
$Owned = @()
if (Test-Path $State) { $Owned = @(Get-Content $State -Raw | ConvertFrom-Json) }
function Test-Port($Port) { $c = New-Object Net.Sockets.TcpClient; try { $a=$c.BeginConnect('127.0.0.1',$Port,$null,$null); if (!$a.AsyncWaitHandle.WaitOne(500)) { return $false }; $c.EndConnect($a); return $true } catch { return $false } finally { $c.Dispose() } }
function Start-Local($Name,$Port,$Exe,$Arguments,$Folder) {
 if (Test-Port $Port) { Write-Host "$Name already listening"; return }
 $p = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $Folder -RedirectStandardOutput "$Logs\$Name.out.log" -RedirectStandardError "$Logs\$Name.err.log" -PassThru -WindowStyle Minimized
 $script:Owned += @{id=$p.Id; started=$p.StartTime.ToUniversalTime().Ticks.ToString(); name=$Name}
 ConvertTo-Json -InputObject @($script:Owned) | Set-Content $State
}
Start-Local 'ollama' 11434 'ollama.exe' 'serve' $Root
Start-Local 'comfyui' 8188 'cmd.exe' '/c run_nvidia_gpu.bat' "$Root\ComfyUI"
Start-Local 'backend' 8765 "$Root\backend\.venv\Scripts\python.exe" '-m uvicorn main:app --host 127.0.0.1 --port 8765 --no-use-colors' "$Root\backend"
if (Test-Port 8765) {
 $version=(Invoke-RestMethod 'http://127.0.0.1:8765/openapi.json').info.version
 if ($version -ne '0.11.0') { throw "Old backend $version is listening on 8765. Stop its verified process and retry." }
}
Start-Local 'frontend'  5173 'cmd.exe' '/c npm run dev -- --strictPort' "$Root\frontend"
$deadline=(Get-Date).AddMinutes(3)
do { $pending=@(@(11434,8188,8765,5173) | Where-Object { !(Test-Port $_) }); if (!$pending.Count) {break}; Start-Sleep 3 } while ((Get-Date) -lt $deadline)
if ($pending.Count) { Write-Warning "Unavailable ports: $pending. Check logs." }
if (Test-Port 5173) { Start-Process 'http://127.0.0.1:5173' }
