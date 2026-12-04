# Global AI Content Studio v0.1
Local prototype: React/TypeScript/Vite, FastAPI, SQLite, Ollama. SQLite is deliberately used for this first release to avoid database setup; PostgreSQL migration is planned. No cloud API calls. Requires Windows authorization if employer-owned.

## Windows setup
Install Python 3.11 or 3.12, Node.js 22, and Ollama if not already installed. In PowerShell, extract this archive to C:\Development\Global-AI-Content-Studio. Open two terminals.

Backend:
```
cd C:\Development\Global-AI-Content-Studio\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8765
```
Use py -3.12 if that is your installed version. Optionally set $env:GACS_DATA='E:\GACS-Storage\data' before starting backend (replace drive letter).

Frontend:
```
cd C:\Development\Global-AI-Content-Studio\frontend
npm install
npm run dev
```
Open http://127.0.0.1:5173. Ensure Ollama is running; use `ollama list` and if needed `ollama pull qwen2.5:7b` (internet required for initial download).

## Acceptance checks
Hardware diagnostics load; create a 1-minute project; select it and generate chapter 1; export script; refresh and verify persistence. Create a 59-minute project (12 chapters) and verify chapter selection. Chapter generation is manual and appends output, including repeated requests. Duration is a narration target, not measured video length. Scripts need fact-checking. No actual MP4 generation in this release. No authentication; bind only to localhost. Dependencies require internet at installation. Hardware detection reports NVIDIA if nvidia-smi is available; Intel GPU/NPU benchmarking is future work.
