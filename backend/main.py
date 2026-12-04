import os, json, uuid, sqlite3, platform, shutil, subprocess
from pathlib import Path
from urllib.request import urlopen, Request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
ROOT=Path(os.getenv('GACS_DATA', str(Path(__file__).parent/'data')))
ROOT.mkdir(parents=True,exist_ok=True)
app=FastAPI(title='GACS',version='0.2.0')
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
        with urlopen(req,timeout=900) as r:return json.load(r)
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

# v0.2 production pipeline
import re, math, threading, time, wave, textwrap
from fastapi.responses import FileResponse
from PIL import Image, ImageDraw, ImageFont
jobs={}
lock=threading.Lock()
class Edit(BaseModel):
    script:str=Field(max_length=500000)
class Build(BaseModel):
    model:str='qwen2.5:7b'
    mode:str='video'
    chapter:int=1
    voice:str=''

def project(id):
    with db() as c:r=c.execute('SELECT * FROM projects WHERE id=?',(id,)).fetchone()
    if not r:raise HTTPException(404,'Project not found')
    return dict(r)
def workspace(id):
    project(id)
    p=ROOT/'projects'/id;p.mkdir(parents=True,exist_ok=True);return p
@app.post('/projects/{id}/edit')
def edit(id:str,e:Edit):
    project(id)
    with lock:
        if jobs.get(id,{}).get('state')=='running':raise HTTPException(409,'Job running')
        with db() as c:c.execute('UPDATE projects SET script=? WHERE id=?',(e.script,id))
    return {'ok':True}

def scenes(script):
    out=[];title='Introduction';skip=False
    for line in script.splitlines():
        line=line.strip()
        if re.match(r'^--- Chapter',line):title=line.strip('- ');skip=False;continue
        if re.match(r'^#+\s*Scene Suggestions',line,re.I):skip=True;continue
        if skip:continue
        if line.startswith('#'):title=line.lstrip('# ').strip();continue
        if not line or line.startswith('['):continue
        line=re.sub(r'^Narrator:\s*','',line).strip('"').replace('**','')
        words=line.split()
        for i in range(0,len(words),45):
            out.append({'title':title,'narration':' '.join(words[i:i+45])})
    return out

def command(args):
    r=subprocess.run([str(a) for a in args],capture_output=True,text=True,errors='replace',timeout=1800)
    if r.returncode:raise RuntimeError(r.stderr[-2000:] or r.stdout[-2000:])
    return r.stdout

def speak(text,path,voice=''):
    import pyttsx3
    engine=pyttsx3.init()
    try:
        if voice:engine.setProperty('voice',voice)
        engine.setProperty('rate',150)
        engine.save_to_file(text,str(path));engine.runAndWait()
    finally:engine.stop()
    if not path.exists() or path.stat().st_size<100:raise RuntimeError('Voice engine produced no audio')
@app.get('/voices')
def voices():
    import pyttsx3
    e=pyttsx3.init()
    try:return [{'id':v.id,'name':v.name} for v in e.getProperty('voices')]
    finally:e.stop()

def slide(scene,path,index,total):
    im=Image.new('RGB',(1280,720),'#101b2d');d=ImageDraw.Draw(im)
    def font(size):
        for f in [Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'arial.ttf','DejaVuSans.ttf']:
            try:return ImageFont.truetype(str(f),size)
            except OSError:pass
        return ImageFont.load_default()
    d.rectangle((0,0,1280,12),fill='#e8bd70');d.text((70,55),'GLOBAL AI CONTENT STUDIO',font=font(24),fill='#e8bd70')
    d.multiline_text((70,125),'\n'.join(textwrap.wrap(scene['title'],40))[:150],font=font(42),fill='white',spacing=8)
    d.multiline_text((70,300),'\n'.join(textwrap.wrap(scene['narration'],65)),font=font(30),fill='#dce7f6',spacing=12)
    d.text((70,665),f'SCENE {index} / {total}',font=font(22),fill='#e8bd70');im.save(path)
def stamp(t):
    ms=round(t*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
def render(id,script,voice,update):
    p=workspace(id);ss=scenes(script)
    if not ss:raise RuntimeError('No narration found')
    ff=shutil.which('ffmpeg');probe=shutil.which('ffprobe')
    if not ff or not probe:raise RuntimeError('FFmpeg/FFprobe not detected; restart backend with updated PATH')
    work=p/'render';work.mkdir(exist_ok=True);subs=[];elapsed=0;clips=[]
    (p/'script.txt').write_text(script,encoding='utf-8')
    for i,s in enumerate(ss,1):
        update(f'Voice and rendering scene {i}/{len(ss)}',10+int(85*(i-1)/len(ss)))
        audio=work/f'{i:04}.wav';audio.unlink(missing_ok=True);png=work/f'{i:04}.png';clip=work/f'{i:04}.mp4'
        speak(s['narration'],audio,voice);slide(s,png,i,len(ss))
        duration=float(command([probe,'-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',audio]).strip())
        command([ff,'-y','-loop','1','-framerate','24','-i',png,'-i',audio,'-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2','-shortest',clip]);clips.append(clip.name)
        words=s['narration'].split();chunks=[words[j:j+10] for j in range(0,len(words),10)]
        for j,ch in enumerate(chunks):subs.append(f'{len(subs)+1}\n{stamp(elapsed+duration*j/len(chunks))} --> {stamp(elapsed+duration*(j+1)/len(chunks))}\n'+ ' '.join(ch)+'\n')
        s['duration']=duration;elapsed+=duration
    (work/'concat.txt').write_text('\n'.join("file '"+x+"'" for x in clips),encoding='utf-8');(p/'subtitles.srt').write_text('\n'.join(subs),encoding='utf-8');(p/'storyboard.json').write_text(json.dumps(ss,ensure_ascii=False,indent=2),encoding='utf-8')
    update('Combining scenes',97)
    command([ff,'-y','-f','concat','-safe','0','-i',work/'concat.txt','-i',p/'subtitles.srt','-map','0:v','-map','0:a','-map','1:0','-c:v','copy','-c:a','copy','-c:s','mov_text','-movflags','+faststart',p/'pending.mp4']);(p/'pending.mp4').replace(p/'final.mp4')

def worker(id,b):
    def update(stage,progress):jobs[id].update(stage=stage,progress=progress)
    try:
        r=project(id);script=r['script'];n=math.ceil(r['minutes']/5)
        if b.mode in ('all','chapter','full'):
            chapters=[b.chapter] if b.mode=='chapter' else list(range(1,n+1))
            if any(c<1 or c>n for c in chapters):raise ValueError('Invalid chapter')
            parts={} if b.mode!='chapter' else {int(m.group(1)):m.group(2).strip() for m in re.finditer(r'--- Chapter (\d+) ---\s*(.*?)(?=--- Chapter \d+ ---|\Z)',script,re.S)}
            for j,c in enumerate(chapters):
                update(f'Generating chapter {c}/{n}',int( (8 if b.mode=='full' else 90)*j/len(chapters)))
                prompt=f"Write only spoken narration in {r['language']} on {r['topic']}, chapter {c} of {n}, about {round(min(5,r['minutes']-(c-1)*5)*130)} words. Use short paragraphs and markdown headings. No scene directions, no stage instructions. Previous chapter summary context: {parts.get(c-1,'')[-1200:]}"
                parts[c]=local('/api/generate',{'model':b.model,'prompt':prompt,'stream':False,'options':{'num_predict':2200}})['response'];script='\n\n'.join(f'--- Chapter {k} ---\n{v}' for k,v in sorted(parts.items()))
                with db() as conn:conn.execute('UPDATE projects SET script=? WHERE id=?',(script,id))
        if b.mode in ('video','full'):render(id,script,b.voice,update)
        elif b.mode=='storyboard':(workspace(id)/'storyboard.json').write_text(json.dumps(scenes(script),ensure_ascii=False,indent=2),encoding='utf-8')
        jobs[id].update(state='done',stage='Completed',progress=100)
    except Exception as e:jobs[id].update(state='error',stage=str(getattr(e,'detail',e)))
@app.post('/projects/{id}/build')
def build(id:str,b:Build):
    project(id)
    if b.mode not in ('all','chapter','full','video','storyboard'):raise HTTPException(400,'Invalid mode')
    with lock:
        if any(j['state']=='running' for j in jobs.values()):raise HTTPException(409,'Another job is running')
        jobs[id]={'state':'running','stage':'Starting','progress':0};threading.Thread(target=worker,args=(id,b),daemon=True).start()
    return jobs[id]
@app.get('/projects/{id}/status')
def status(id:str):
    p=workspace(id);return {**jobs.get(id,{'state':'idle','stage':'Ready','progress':0}),'video':(p/'final.mp4').exists(),'storyboard':(p/'storyboard.json').exists()}
@app.get('/projects/{id}/asset/{name}')
def asset(id:str,name:str):
    if name not in ('final.mp4','storyboard.json','subtitles.srt','script.txt'):raise HTTPException(404)
    p=workspace(id)/name
    if not p.is_file():raise HTTPException(404,'Asset not generated')
    return FileResponse(p,media_type='video/mp4' if name=='final.mp4' else None)
