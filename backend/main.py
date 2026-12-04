import os, json, uuid, sqlite3, platform, shutil, subprocess
from pathlib import Path
from urllib.request import urlopen, Request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
ROOT=Path(os.getenv('GACS_DATA', str(Path(__file__).parent/'data')))
ROOT.mkdir(parents=True,exist_ok=True)
app=FastAPI(title='GACS',version='0.1.0')
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],allow_methods=['*'],allow_headers=['*'])
def db():
    c=sqlite3.connect(ROOT/'projects.db'); c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, topic TEXT, language TEXT, minutes REAL, script TEXT)'); return c
class Project(BaseModel):
    topic:str=Field(min_length=1,max_length=500)
    language:str='English'
    minutes:float=Field(default=1,ge=.25,le=240)
class Script(BaseModel):
    model:str='qwen2.5:7b'
    chapter:int=Field(default=1,ge=1)
def local(path,payload=None):
    try:
        req=Request('http://127.0.0.1:11434'+path,data=json.dumps(payload).encode() if payload else None,headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=300) as r:return json.load(r)
    except Exception as e:raise HTTPException(503,f'Local Ollama unavailable: {e}')
@app.get('/hardware')
def hardware():
    gpu='Not detected'
    if shutil.which('nvidia-smi'):
        try:gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader'],text=True,timeout=10).strip()
        except Exception:pass
    import psutil
    return {'os':platform.platform(),'logical_cpu':os.cpu_count(),'ram_gb':round(psutil.virtual_memory().total/1024**3,1),'gpu':gpu,'free_gb':round(shutil.disk_usage(ROOT).free/1024**3,1),'storage':str(ROOT.resolve()),'ffmpeg':bool(shutil.which('ffmpeg'))}
@app.get('/models')
def models():return local('/api/tags')
@app.get('/projects')
def projects():
    with db() as c:return [dict(r) for r in c.execute('SELECT * FROM projects ORDER BY rowid DESC')]
@app.post('/projects')
def create(p:Project):
    id=str(uuid.uuid4())
    with db() as c:c.execute('INSERT INTO projects VALUES (?,?,?,?,?)',(id,p.topic,p.language,p.minutes,''))
    return {'id':id,**p.model_dump(),'script':''}
@app.post('/projects/{id}/script')
def generate(id:str,s:Script):
    with db() as c:r=c.execute('SELECT * FROM projects WHERE id=?',(id,)).fetchone()
    if not r:raise HTTPException(404,'Project not found')
    import math
    chapters=math.ceil(r['minutes']/5)
    if s.chapter>chapters:raise HTTPException(400,'Chapter exceeds project duration')
    length=min(5,r['minutes']-(s.chapter-1)*5)
    prompt=f"Write original educational narration in {r['language']} about {r['topic']}. Chapter {s.chapter} of {chapters}, approximately {round(length*130)} spoken words. Include scene suggestions separately. Avoid invented facts and flag claims needing verification. Do not repeat introductions in later chapters."
    result=local('/api/generate',{'model':s.model,'prompt':prompt,'stream':False,'options':{'num_predict':3000}})['response']
    with db() as c:
        old=c.execute('SELECT script FROM projects WHERE id=?',(id,)).fetchone()[0]
        c.execute('UPDATE projects SET script=? WHERE id=?',(old+f'\n\n--- Chapter {s.chapter} ---\n'+result,id))
    return {'script':result}
