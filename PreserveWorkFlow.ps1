cd "C:\Development\Global-AI-Content-Studio-GACS"

New-Item -ItemType Directory -Path ".\workflows" -Force

Copy-Item `
    ".\ComfyUI\ComfyUI\GACS_SD15_Quadro_P520_Workflow.json" `
    ".\workflows\" -Force