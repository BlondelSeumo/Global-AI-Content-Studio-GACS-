# GACS v0.3
Upgrade from v0.2: stop both servers, back up your entire existing folder (especially backend/data/projects.db), then copy the contents of this release over the existing folder. Do not delete backend/data. The existing SQLite schema is unchanged. Localhost only; no authentication.

Backend PowerShell:
```powershell
cd C:\Development\Global-AI-Content-Studio-GACS\backend
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
where.exe ffmpeg
where.exe ffprobe
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8765
```
If .venv is missing, first run `py -3.11 -m venv .venv`. Keep Ollama running. Frontend in another terminal:
```powershell
cd C:\Development\Global-AI-Content-Studio-GACS\frontend
npm install
npm run dev
```
Open http://127.0.0.1:5173. Select an existing project, choose a matching installed Windows voice, and render existing script. Or create a short project and Generate complete video. Generate all chapters replaces existing script; chapter generation replaces that chapter. Save edits before leaving the project. Jobs run in memory and are lost on backend restart. Output is backend/data/projects/<UUID>/final.mp4 (or under GACS_DATA if configured). Intermediate assets are retained. A previous successful video remains available if a new render fails. Subtitle timing is approximate, with selectable MP4 subtitles and separate SRT. Slides are static 720p, not AI images; actual duration follows speech. Voice quality/language depends on installed Windows SAPI voices; complex scripts may require future typography improvements. Test a short English video first. No paid API calls. Dependencies need internet on first install. Linux synthetic audio rendering tested; Windows SAPI, Ollama integration and browser build require local validation.

## v0.3 upgrade notes
Use the same commands above, upgrading from v0.2. Existing data schema is unchanged. New settings: 720p/1080p, landscape/portrait/square, gentle zoom motion, redesigned text cards, optional local music (use licensed audio), and optional Piper voice. Default Windows voice requires no new dependencies. For Piper, install a compatible Piper CLI separately, add its executable to PATH, and obtain a compatible ONNX voice and matching .onnx.json configuration; enter the full ONNX path. Piper CLI must support --model and --output_file. Word-count checking retries short chapters up to twice; duration is not guaranteed. Subtitle timing remains approximate. No AI-generated imagery or editable per-scene UI yet. Python syntax, slide creation and synthetic audio rendering tested locally; Windows voice, Piper, Ollama and browser build not tested here.

## v0.4 — local AI Image Studio
Back up the existing installation and overlay backend/frontend files. Preserve backend/data, generated, ComfyUI and .venv. Start ComfyUI in its outer portable directory using:
```powershell
cd C:\Development\Global-AI-Content-Studio-GACS\ComfyUI
.\python_embeded\python.exe -s .\ComfyUI\main.py --windows-standalone-build --lowvram --preview-method none --listen 127.0.0.1 --port 8188
```
Start backend and frontend as above. Open AI Image Studio, refresh connection, select the existing SD1.5 checkpoint, choose Standard and generate. Do not run Ollama/video jobs concurrently on the 4 GB GPU. Other profiles are experimental. Gallery files and JSON metadata are in generated/; old ComfyUI output remains separate. Jobs are in memory; restart loses tracking. Cancellation removes queued jobs or discards a running result without interrupting other ComfyUI users. Timeout does not stop the ComfyUI job. No automatic service launch, scene-to-video integration, prompt assistant or exact sampling progress in this increment. Existing video workflow remains unchanged. Localhost only, no authentication. Python syntax checked; live Windows/ComfyUI and browser tests required.
