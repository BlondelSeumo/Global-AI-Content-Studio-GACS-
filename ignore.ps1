cd "C:\Development\Global-AI-Content-Studio-GACS"

@'

# ==========================================
# Global AI Content Studio (GACS)
# Local dependencies and generated files
# ==========================================

# ComfyUI local installation
/ComfyUI/

# AI models
*.safetensors
*.ckpt
*.gguf
*.pth
*.onnx

# Python environments
.venv/
venv/
python_embeded/
__pycache__/
*.pyc
*.pyo
.pytest_cache/

# Node.js dependencies
node_modules/
dist/
.vite/

# Generated media
/generated/
/backend/generated/
/backend/output/
/backend/outputs/

# Local databases
*.db
*.sqlite
*.sqlite3

# Environment variables and secrets
.env
.env.*
!.env.example

# Logs and temporary files
*.log
*.tmp
*.temp
*.cache

# Downloaded archives
*.zip
*.7z
*.tar.gz

# IDE and operating system
.vscode/
.idea/
Thumbs.db
.DS_Store

'@ | Add-Content -Path ".gitignore" -Encoding UTF8

Write-Host "GACS .gitignore updated successfully." -ForegroundColor Green