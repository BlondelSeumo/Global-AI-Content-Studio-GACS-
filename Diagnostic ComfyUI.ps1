$services = @(
    @{Name="GACS Frontend"; Port=5173},
    @{Name="GACS Backend"; Port=8765},
    @{Name="ComfyUI"; Port=8188},
    @{Name="Ollama"; Port=11434}
)

foreach ($service in $services) {
    $running = Test-NetConnection `
        -ComputerName 127.0.0.1 `
        -Port $service.Port `
        -InformationLevel Quiet `
        -WarningAction SilentlyContinue

    if ($running) {
        Write-Host "$($service.Name) - RUNNING" -ForegroundColor Green
    }
    else {
        Write-Host "$($service.Name) - NOT REACHABLE" -ForegroundColor Red
    }
}