
$ErrorActionPreference = "Stop"

# ==============================================
# GACS - Automated AI Image Generation Test
# ==============================================

$ComfyURL = "http://127.0.0.1:8188"
$Root = "C:\Development\Global-AI-Content-Studio-GACS"
$Destination = Join-Path $Root "generated"

$Checkpoint = "v1-5-pruned-emaonly.safetensors"

$PositivePrompt = "A futuristic artificial intelligence research laboratory, advanced computers, holographic displays, cinematic lighting, highly detailed, realistic photography"

$NegativePrompt = "blurry, low quality, distorted, watermark, text, artifacts"

$Seed = Get-Random -Minimum 1 -Maximum 2147483647

$Stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

try {

    # STEP 1 - Check ComfyUI connectivity

    Write-Host "`n[1/6] Checking ComfyUI connectivity..." -ForegroundColor Cyan

    $Stats = Invoke-RestMethod `
        -Uri "$ComfyURL/system_stats" `
        -TimeoutSec 15

    Write-Host "ComfyUI version: $($Stats.system.comfyui_version)" -ForegroundColor Green
    Write-Host "GPU: $($Stats.devices[0].name)" -ForegroundColor Green

    # STEP 2 - Prepare output directory

    Write-Host "`n[2/6] Preparing output directory..." -ForegroundColor Cyan

    New-Item -ItemType Directory `
        -Path $Destination -Force | Out-Null

    # STEP 3 - Build workflow

    Write-Host "`n[3/6] Preparing AI workflow..." -ForegroundColor Cyan

    $Workflow = @{
        "1" = @{
            class_type = "CheckpointLoaderSimple"
            inputs = @{
                ckpt_name = $Checkpoint
            }
        }

        "2" = @{
            class_type = "CLIPTextEncode"
            inputs = @{
                text = $PositivePrompt
                clip = @("1", 1)
            }
        }

        "3" = @{
            class_type = "CLIPTextEncode"
            inputs = @{
                text = $NegativePrompt
                clip = @("1", 1)
            }
        }

        "4" = @{
            class_type = "EmptyLatentImage"
            inputs = @{
                width = 512
                height = 512
                batch_size = 1
            }
        }

        "5" = @{
            class_type = "KSampler"
            inputs = @{
                seed = $Seed
                steps = 20
                cfg = 7.0
                sampler_name = "euler"
                scheduler = "normal"
                denoise = 1.0
                model = @("1", 0)
                positive = @("2", 0)
                negative = @("3", 0)
                latent_image = @("4", 0)
            }
        }

        "6" = @{
            class_type = "VAEDecode"
            inputs = @{
                samples = @("5", 0)
                vae = @("1", 2)
            }
        }

        "7" = @{
            class_type = "SaveImage"
            inputs = @{
                filename_prefix = "GACS_API_Test"
                images = @("6", 0)
            }
        }
    }

    # STEP 4 - Submit generation request

    Write-Host "`n[4/6] Submitting generation request..." -ForegroundColor Cyan

    $Body = @{
        prompt = $Workflow
        client_id = [guid]::NewGuid().ToString()
    } | ConvertTo-Json -Depth 20

    $Response = Invoke-RestMethod `
        -Uri "$ComfyURL/prompt" `
        -Method Post `
        -ContentType "application/json" `
        -Body $Body `
        -TimeoutSec 30

    $PromptID = $Response.prompt_id

    if ([string]::IsNullOrWhiteSpace($PromptID)) {
        throw "ComfyUI did not return a valid Prompt ID."
    }

    Write-Host "Job submitted successfully." -ForegroundColor Green
    Write-Host "Prompt ID: $PromptID"

    # STEP 5 - Monitor generation

    Write-Host "`n[5/6] Monitoring image generation..." -ForegroundColor Cyan

    $Job = $null
    $MonitorTimer = [System.Diagnostics.Stopwatch]::StartNew()

    do {

        Start-Sleep -Seconds 5

        $HistoryURL = "$ComfyURL/history/$PromptID"

        $History = Invoke-RestMethod `
            -Uri $HistoryURL `
            -TimeoutSec 30

        $Job = $History.$PromptID

        if ($Job -and $Job.status.status_str -eq "error") {
            $Job.status | ConvertTo-Json -Depth 20
            throw "ComfyUI image generation failed."
        }

        if ($Job -and $Job.status.completed) {
            break
        }

        $Elapsed = [math]::Round($MonitorTimer.Elapsed.TotalSeconds)

        Write-Host "Generating image... $Elapsed seconds" -ForegroundColor Yellow

        if ($MonitorTimer.Elapsed.TotalMinutes -ge 15) {
            throw "Generation timed out after 15 minutes."
        }

    } while ($true)

    if ($Job.status.status_str -ne "success") {
        throw "Generation did not complete successfully."
    }

    Write-Host "Image generation completed!" -ForegroundColor Green

    # STEP 6 - Retrieve generated image

    Write-Host "`n[6/6] Retrieving generated image..." -ForegroundColor Cyan

    $Image = $Job.outputs.'7'.images[0]

    if (-not $Image -or -not $Image.filename) {
        throw "No generated image was returned."
    }

    $Filename = [uri]::EscapeDataString($Image.filename)
    $Subfolder = [uri]::EscapeDataString([string]$Image.subfolder)
    $Type = [uri]::EscapeDataString($Image.type)

    $ImageURL = "$ComfyURL/view?filename=$Filename&subfolder=$Subfolder&type=$Type"

    $OutputFile = Join-Path $Destination $Image.filename

    Invoke-WebRequest `
        -Uri $ImageURL `
        -OutFile $OutputFile `
        -UseBasicParsing `
        -TimeoutSec 60

    $Stopwatch.Stop()

    Write-Host "`n========================================" -ForegroundColor Green
    Write-Host "GACS IMAGE GENERATION SUCCESSFUL" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Green

    Write-Host "Prompt ID: $PromptID"
    Write-Host "Seed: $Seed"
    Write-Host "Resolution: 512 x 512"
    Write-Host "Total time: $([math]::Round($Stopwatch.Elapsed.TotalSeconds, 2)) seconds"
    Write-Host "Output: $OutputFile"

    Invoke-Item $OutputFile

}
catch {

    Write-Host "`n========================================" -ForegroundColor Red
    Write-Host "GACS IMAGE GENERATION FAILED" -ForegroundColor Red
    Write-Host "========================================" -ForegroundColor Red

    Write-Host $_.Exception.Message -ForegroundColor Red

    if ($_.ErrorDetails.Message) {
        Write-Host $_.ErrorDetails.Message -ForegroundColor Red
    }

    exit 1
}
