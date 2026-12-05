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

## v0.5 — cinematic production
Overlay this release on v0.4 after backing up and stopping frontend/backend. Keep ComfyUI, generated, workflows, backend/data and virtual environment. Start ComfyUI, Ollama, backend and frontend using the existing commands. Select a short project, generate narration or paste a script, select AI illustrations, then Render existing script. Generate complete video creates a new script first. Images are generated sequentially using the existing SD1.5 checkpoint. The 15-second target is a word-count estimate; actual scene duration follows speech. Images are cached per project and settings; retry Render existing script to reuse completed images. Cancel is cooperative between operations, not immediate. Scene preview is read-only. No automatic service startup or per-scene editing yet. Existing slide mode remains available by unchecking AI illustrations. Test landscape/portrait profiles locally; 512-square is the validated profile. Python syntax checked; Windows, live model calls and frontend build require UAT.

## v0.6 — narration and scene segmentation
Overlay on v0.5; preserve data, ComfyUI, generated, workflows and virtual environment. Install requirements again. Edge neural voices require internet and send narration text to the online service; select a matching voice. Windows and optional Piper remain offline. Sentence-aware segmentation is heuristic and may split abbreviations; long sentences are retained. Storyboard preview uses the selected scene duration. Elapsed time is displayed and scene image metadata is saved progressively. Retry rendering to reuse cached images; audio and video clips are regenerated. Kokoro, exact subtitle alignment, persistent job resume and ETA are not implemented in this increment. Python syntax and segmentation smoke tests passed; live Windows, neural voice and frontend UAT pending.

## v0.7
No new dependencies. Render existing script with unchanged settings to reuse cached audio and AI images. Clips are re-encoded. ETA is approximate. Speed applies to Windows and Edge only. Full job recovery and voice preview are deferred.

## v0.9
See UPGRADE-v0.9.md for cinematic controls and installation.
