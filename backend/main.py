import os, json, uuid, sqlite3, platform, shutil, subprocess
from pathlib import Path
from typing import Literal
from urllib.request import urlopen, Request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
ROOT=Path(os.getenv('GACS_DATA', str(Path(__file__).parent/'data')))
ROOT.mkdir(parents=True,exist_ok=True)
app=FastAPI(title='GACS',version='0.11.0')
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
    result=local('/api/generate',{'model':s.model,'prompt':prompt,'stream':False,'keep_alive':0,'options':{'num_predict':3000}})['response']
    with db() as c:
        old=c.execute('SELECT script FROM projects WHERE id=?',(id,)).fetchone()[0]
        c.execute('UPDATE projects SET script=? WHERE id=?',(old+f'\n\n--- Chapter {s.chapter} ---\n'+result,id))
    return {'script':result}

# v0.2 production pipeline
import re, math, threading, time, wave, textwrap, hashlib
from fastapi.responses import FileResponse
from PIL import Image, ImageDraw, ImageFont
jobs={}
lock=threading.Lock()
class Edit(BaseModel):
    script:str=Field(max_length=500000)
class Build(BaseModel):
    model:str='qwen2.5:7b'
    mode:str='video'
    edited:bool=False
    chapter:int=1
    voice:str=''
    engine:str='system'
    piper_model:str=''
    resolution:str='720p'
    aspect:str='16:9'
    motion:bool=True
    camera:Literal["zoom_in","zoom_out","pan_left","pan_right","static"]="zoom_in"
    transition:Literal["cut","fade","white"]="fade"
    transition_seconds:float=Field(default=.4,ge=0,le=2)
    subtitle_mode:Literal["soft","none"]="soft"
    music:str=''
    ai_images:bool=True
    checkpoint:str='v1-5-pruned-emaonly.safetensors'
    visual_style:str='cinematic documentary photography'
    rate:int=Field(default=0,ge=-50,le=50)
    music_volume:float=Field(default=.10,ge=0,le=1)
    scene_seconds:int=Field(default=15,ge=5,le=60)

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

def scenes(script, limit=45):
    out=[]; title='Introduction'; skip=False; pending=[]
    def flush():
        if pending: out.append({'title':title,'narration':' '.join(pending)}); pending.clear()
    for line in script.splitlines():
        line=line.strip()
        if re.match(r'^--- Chapter',line):
            flush(); title=line.strip('- '); skip=False; continue
        if re.match(r'^#+\s*Scene Suggestions',line,re.I): flush(); skip=True; continue
        if skip: continue
        if line.startswith('#'): flush(); title=line.lstrip('# ').strip(); continue
        if not line or line.startswith('['): continue
        line=re.sub(r'^Narrator:\s*','',line).strip('"').replace('**','')
        for sentence in re.split(r'(?<=[.!?。！？])\s+|(?<=[。！？])',line):
            if not sentence.strip(): continue
            if pending and len(' '.join(pending).split())+len(sentence.split())>limit: flush()
            pending.append(sentence.strip())
    flush(); return out

def command(args):
    r=subprocess.run([str(a) for a in args],capture_output=True,text=True,errors='replace',timeout=1800)
    if r.returncode:raise RuntimeError(r.stderr[-2000:] or r.stdout[-2000:])
    return r.stdout

def speak(text,path,voice='',engine_name='system',model='',rate=0):
    if engine_name=='edge':
        import asyncio, edge_tts
        if not voice: raise RuntimeError('Select an Edge neural voice')
        temp=path.with_suffix('.mp3')
        asyncio.run(edge_tts.Communicate(text,voice,rate=f'{rate:+d}%').save(str(temp)))
        command(['ffmpeg','-y','-i',temp,path]); temp.unlink(missing_ok=True)
        return
    if engine_name=='piper':
        exe=shutil.which('piper')
        if not exe:raise RuntimeError('Piper not found on PATH')
        if not Path(model).is_file():raise RuntimeError('Piper ONNX model not found')
        r=subprocess.run([exe,'--model',model,'--output_file',str(path)],input=text.encode('utf-8'),capture_output=True,timeout=300)
        if r.returncode or not path.exists() or path.stat().st_size<100:raise RuntimeError('Piper failed: '+r.stderr.decode(errors='replace')[-1000:])
        return
    import pyttsx3
    engine=pyttsx3.init()
    try:
        if voice:engine.setProperty('voice',voice)
        engine.setProperty('rate',round(150*(1+rate/100)))
        engine.save_to_file(text,str(path));engine.runAndWait()
    finally:engine.stop()
    if not path.exists() or path.stat().st_size<100:raise RuntimeError('Voice engine produced no audio')
@app.get('/voices')
def voices():
    import pyttsx3
    e=pyttsx3.init()
    try:return [{'id':v.id,'name':v.name} for v in e.getProperty('voices')]
    finally:e.stop()

def dimensions(b):
    h=1080 if b.resolution=='1080p' else 720
    return (h*16//9,h) if b.aspect=='16:9' else ((h,h*16//9) if b.aspect=='9:16' else (h,h))
def slide(scene,path,index,total,b):
    w,h=dimensions(b);im=Image.new('RGB',(w,h),'#101b2d');d=ImageDraw.Draw(im)
    scale=min(w,h)/720
    def font(size,bold=False):
        for f in [Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/('arialbd.ttf' if bold else 'arial.ttf'),'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf']:
            try:return ImageFont.truetype(str(f),max(12,int(size*scale)))
            except OSError:pass
        return ImageFont.load_default()
    def wrap(text,f,maxw):
        lines=[];line=''
        for word in text.split():
            test=(line+' '+word).strip()
            if line and d.textlength(test,font=f)>maxw:lines.append(line);line=word
            else:line=test
        return '\n'.join(lines+[line])
    m=int(min(w,h)*.09);accent=['#e8bd70','#72c9d1','#a7b9f5'][index%3]
    d.rectangle((0,0,w,int(h*.012)),fill=accent)
    d.ellipse((w*.76,-h*.17,w*1.15,h*.32),fill='#20354e')
    d.text((m,m),'GLOBAL AI CONTENT STUDIO',font=font(20,True),fill=accent)
    title=wrap(scene['title'],font(38,True),w-2*m)
    d.multiline_text((m,h*.20),title,font=font(38,True),fill='white',spacing=6)
    words=scene['narration'].split(); summary=' '.join(words[:22])+('…' if len(words)>22 else '')
    d.rounded_rectangle((m,h*.43,w-m,h*.78),radius=int(18*scale),fill='#1c3048')
    d.multiline_text((m*1.3,h*.48),wrap(summary,font(28),w-2.6*m),font=font(28),fill='#e4edf7',spacing=9)
    d.rectangle((m,h*.89,w-m,h*.90),fill='#34485f');d.rectangle((m,h*.89,m+(w-2*m)*index/total,h*.90),fill=accent)
    d.text((m,h*.92),f'SCENE {index:02} / {total:02}',font=font(18),fill=accent);im.save(path)
def stamp(t):
    ms=round(t*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
def render(id,script,b,update):
    p=workspace(id);ss=json.loads((p/'edited_storyboard.json').read_text(encoding='utf-8')) if b.edited else scenes(script,max(10,round(b.scene_seconds*2.5)))
    from cinematic import prepare,fit
    from effects import video_filter
    cancelled=lambda: jobs[id].get("cancel_requested",False)
    if not ss:raise RuntimeError('No narration found')
    if b.ai_images:
        from visual import call
        if b.checkpoint not in call("/models/checkpoints"):raise RuntimeError("Checkpoint not installed")
        for i,s in enumerate(ss,1):
            if s.get('image') and (p/'scene_images'/s['image']).is_file():continue
            source,prompt=prepare(s,i,p/"scene_images",b,project(id)["topic"],local,lambda stage:update(f"{stage}: scene {i}/{len(ss)}",10+int(65*(i-1)/len(ss))),cancelled)
            s.update(image=source.name,prompt=prompt)
            (p/'storyboard.json').write_text(json.dumps(ss,ensure_ascii=False,indent=2),encoding='utf-8')
        (p/"storyboard.json").write_text(json.dumps(ss,ensure_ascii=False,indent=2),encoding="utf-8")
    if not ss:raise RuntimeError('No narration found')
    ff=shutil.which('ffmpeg');probe=shutil.which('ffprobe')
    if not ff or not probe:raise RuntimeError('FFmpeg/FFprobe not detected; restart backend with updated PATH')
    work=p/'render';work.mkdir(exist_ok=True);subs=[];elapsed=0;clips=[]
    (p/'script.txt').write_text(script,encoding='utf-8')
    for i,s in enumerate(ss,1):
        if cancelled():raise InterruptedError('Cancelled')
        update(f'Voice and rendering scene {i}/{len(ss)}',75+int(20*(i-1)/len(ss)))
        key=hashlib.sha256(json.dumps([s['narration'],b.voice,b.engine,b.piper_model,b.rate],ensure_ascii=False).encode()).hexdigest()[:24]
        audio=work/f'{key}.wav';png=work/f'{i:04}.png';clip=work/f'{i:04}.mp4'
        if not audio.is_file():
            tmp=work/f'{key}.pending.wav';tmp.unlink(missing_ok=True)
            speak(s['narration'],tmp,b.voice,b.engine,b.piper_model,b.rate)
            command([probe,'-v','error','-show_entries','format=duration',tmp]);tmp.replace(audio)
        if cancelled():raise InterruptedError('Cancelled')
        if s.get('image'):fit(p/'scene_images'/s['image'],png,dimensions(b))
        else:slide(s,png,i,len(ss),b)
        duration=float(command([probe,'-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',audio]).strip())
        w,h=dimensions(b)
        camera=s.get('camera') or b.camera if b.motion else 'static'
        transition=s.get('transition') or b.transition
        filters=['-vf',video_filter(w,h,duration,camera,transition,b.transition_seconds)]
        command([ff,'-y','-filter_threads','2','-loop','1','-framerate','30','-i',png,'-i',audio,*filters,'-t',str(duration),'-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-ar','48000','-ac','2',clip]);clips.append(clip.name)
        words=s['narration'].split();chunks=[words[j:j+10] for j in range(0,len(words),10)]
        for j,ch in enumerate(chunks):subs.append(f'{len(subs)+1}\n{stamp(elapsed+duration*j/len(chunks))} --> {stamp(elapsed+duration*(j+1)/len(chunks))}\n'+ ' '.join(ch)+'\n')
        s['duration']=duration;s['status']='rendered';elapsed+=duration
        (p/'storyboard.json').write_text(json.dumps(ss,ensure_ascii=False,indent=2),encoding='utf-8')
    (work/'concat.txt').write_text('\n'.join("file '"+x+"'" for x in clips),encoding='utf-8');(p/'subtitles.srt').write_text('\n'.join(subs),encoding='utf-8');(p/'storyboard.json').write_text(json.dumps(ss,ensure_ascii=False,indent=2),encoding='utf-8')
    if cancelled():raise InterruptedError('Cancelled')
    update('Combining scenes',97)
    command([ff,'-y','-f','concat','-safe','0','-i',work/'concat.txt',*(['-i',p/'subtitles.srt'] if b.subtitle_mode=='soft' else []),'-map','0:v','-map','0:a',*(['-map','1:0','-c:s','mov_text'] if b.subtitle_mode=='soft' else []),'-c:v','copy','-c:a','copy','-movflags','+faststart',p/'pending.mp4']);
    if b.music:
        if not Path(b.music).is_file():raise RuntimeError('Music file not found')
        command([ff,'-y','-i',p/'pending.mp4','-stream_loop','-1','-i',b.music,'-filter_complex',f'[1:a]volume={b.music_volume}[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]','-map','0:v','-map','[a]','-map','0:s?','-c:v','copy','-c:a','aac','-c:s','copy','-movflags','+faststart',p/'mixed.mp4']);(p/'mixed.mp4').replace(p/'pending.mp4')
    (p/'pending.mp4').replace(p/'final.mp4')

def worker(id,b):
    def update(stage,progress):jobs[id].update(stage=stage,progress=progress)
    try:
        r=project(id);script=r['script'];n=math.ceil(r['minutes']/5)
        if b.mode in ('all','chapter','full'):
            chapters=[b.chapter] if b.mode=='chapter' else list(range(1,n+1))
            if any(c<1 or c>n for c in chapters):raise ValueError('Invalid chapter')
            parts={} if b.mode!='chapter' else {int(m.group(1)):m.group(2).strip() for m in re.finditer(r'--- Chapter (\d+) ---\s*(.*?)(?=--- Chapter \d+ ---|\Z)',script,re.S)}
            for j,c in enumerate(chapters):
                if jobs[id].get("cancel_requested"):raise InterruptedError("Cancelled")
                update(f'Generating chapter {c}/{n}',int( (8 if b.mode=='full' else 90)*j/len(chapters)))
                prompt=f"Write only spoken narration in {r['language']} on {r['topic']}, chapter {c} of {n}, about {round(min(5,r['minutes']-(c-1)*5)*150)} words. Use short paragraphs and markdown headings. No scene directions, no stage instructions. Previous chapter summary context: {parts.get(c-1,'')[-1200:]}"
                target=round(min(5,r['minutes']-(c-1)*5)*150)
                prompt+=f' Aim for {target} spoken words, not an outline. Develop concrete examples.'
                parts[c]=local('/api/generate',{'model':b.model,'prompt':prompt,'stream':False,'keep_alive':0,'options':{'num_predict':2200}})['response']
                for attempt in range(2):
                    count=sum(len(x['narration'].split()) for x in scenes(parts[c]))
                    if count>=target*.9:break
                    extra=local('/api/generate',{'model':b.model,'prompt':f"Continue this narration in {r['language']} with {target-count} additional spoken words, new examples, no repeated introduction or scene directions: {parts[c][-1800:]}",'stream':False,'keep_alive':0,'options':{'num_predict':1800}})['response']
                    parts[c]+='\n\n'+extra
                script='\n\n'.join(f'--- Chapter {k} ---\n{v}' for k,v in sorted(parts.items()))
                with db() as conn:conn.execute('UPDATE projects SET script=? WHERE id=?',(script,id))
        if b.mode in ('video','full'):render(id,script,b,update)
        elif b.mode=='storyboard':(workspace(id)/'storyboard.json').write_text(json.dumps(scenes(script,max(10,round(b.scene_seconds*2.5))),ensure_ascii=False,indent=2),encoding='utf-8')
        jobs[id].update(state='done',stage='Completed',progress=100)
    except InterruptedError:jobs[id].update(state='cancelled',stage='Cancelled; completed images retained')
    except Exception as e:jobs[id].update(state='error',stage=str(getattr(e,'detail',e)))
    finally:jobs[id]['ended']=time.time()
@app.post('/projects/{id}/build')
def build(id:str,b:Build):
    project(id)
    if b.engine not in ('system','piper','edge') or b.resolution not in ('720p','1080p') or b.aspect not in ('16:9','9:16','1:1'):raise HTTPException(400,'Invalid production settings')
    if b.edited and (b.mode!='video' or not (workspace(id)/'edited_storyboard.json').is_file()):raise HTTPException(400,'Save edited storyboard first')
    if b.mode not in ('all','chapter','full','video','storyboard'):raise HTTPException(400,'Invalid mode')
    with lock:
        if any(j['state']=='running' for j in jobs.values()):raise HTTPException(409,'Another job is running')
        jobs[id]={'state':'running','stage':'Starting','progress':0,'started':time.time()};threading.Thread(target=worker,args=(id,b),daemon=True).start()
    return jobs[id]
@app.get('/projects/{id}/status')
def status(id:str):
    p=workspace(id);j=jobs.get(id,{});elapsed=max(0,int(j.get('ended',time.time())-j.get('started',time.time()))) if j else 0;return {'elapsed':elapsed,'eta':round(elapsed*(100-j['progress'])/j['progress']) if j.get('state')=='running' and j.get('progress',0)>0 else None,**jobs.get(id,{'state':'idle','stage':'Ready','progress':0}),'video':(p/'final.mp4').exists(),'storyboard':(p/'storyboard.json').exists()}
@app.get('/projects/{id}/asset/{name}')
def asset(id:str,name:str):
    if name not in ('final.mp4','storyboard.json','subtitles.srt','script.txt'):raise HTTPException(404)
    p=workspace(id)/name
    if not p.is_file():raise HTTPException(404,'Asset not generated')
    return FileResponse(p,media_type='video/mp4' if name=='final.mp4' else None)

@app.post('/projects/{id}/cancel')
def cancel_production(id:str):
    project(id)
    if jobs.get(id,{}).get('state')=='running':jobs[id]['cancel_requested']=True
    return jobs.get(id,{})

@app.get('/projects/{id}/scene-image/{name}')
def scene_image(id:str,name:str):
    if not re.fullmatch(r'[a-f0-9]{20}\.png',name):raise HTTPException(404)
    p=workspace(id)/'scene_images'/name
    if not p.is_file():raise HTTPException(404)
    return FileResponse(p,media_type='image/png')

from visual import router as visual_router
app.include_router(visual_router)

class SceneEdit(BaseModel):
    title:str=Field(max_length=500)
    narration:str=Field(min_length=1,max_length=20000)
    image:str|None=None
    prompt:str=''
    camera:Literal['zoom_in','zoom_out','pan_left','pan_right','static']|None=None
    transition:Literal['cut','fade','white']|None=None
class BoardEdit(BaseModel):
    scenes:list[SceneEdit]=Field(min_length=1,max_length=2000)
@app.get('/projects/{id}/editor')
def editor_get(id:str):
    p=workspace(id)
    f=p/'edited_storyboard.json'
    if not f.exists():f=p/'storyboard.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else []
@app.post('/projects/{id}/editor')
def editor_save(id:str,b:BoardEdit):
    p=workspace(id)
    with lock:
        if jobs.get(id,{}).get('state')=='running':raise HTTPException(409,'Job running')
        for s in b.scenes:
            if not s.narration.strip():raise HTTPException(400,'Empty narration')
            if s.image and (not re.fullmatch(r'[a-f0-9]{20}\.png',s.image) or not (p/'scene_images'/s.image).is_file()):raise HTTPException(400,'Invalid image')
        f=p/'edited_storyboard.json';tmp=f.with_suffix('.tmp');tmp.write_text(json.dumps([s.model_dump() for s in b.scenes],ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(f)
    return {'ok':True}
@app.get('/services')
def services():
    from concurrent.futures import ThreadPoolExecutor
    targets=[('Frontend',5173,'/'),('Backend',8765,'/openapi.json'),('ComfyUI',8188,'/system_stats'),('Ollama',11434,'/api/tags')]
    def check(t):
        name,port,path=t
        try:
            with urlopen(f'http://127.0.0.1:{port}{path}',timeout=3) as r:ok=r.status==200
        except Exception:ok=False
        return dict(name=name,port=port,online=ok)
    with ThreadPoolExecutor(max_workers=4) as pool:return list(pool.map(check,targets))

import sys
from dubbing import install as install_dubbing
install_dubbing(sys.modules[__name__])

from social import install as install_social
install_social(sys.modules[__name__])
