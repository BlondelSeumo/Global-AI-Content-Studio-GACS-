import json, time, uuid, threading, os, random
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
router=APIRouter(prefix='/visual')
BASE='http://127.0.0.1:8188'
OUT=Path(os.getenv('GACS_IMAGES',str(Path(__file__).resolve().parents[1]/'generated')))
OUT.mkdir(parents=True,exist_ok=True)
jobs={}; lock=threading.Lock()
def call(path,body=None):
    req=Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=20) as r:return json.load(r)
class ImageRequest(BaseModel):
    prompt:str=Field(min_length=1,max_length=5000)
    negative:str=Field(default='blurry, distorted, watermark, low quality',max_length=5000)
    checkpoint:str='v1-5-pruned-emaonly.safetensors'
    profile:str='standard'
    steps:int=Field(default=20,ge=1,le=40)
    cfg:float=Field(default=7,ge=1,le=15)
    seed:int=Field(default=-1,ge=-1,le=2147483647)
PROFILES={'cinematic_landscape':(640,384),'cinematic_portrait':(384,640),'fast':(384,384),'standard':(512,512),'quality':(512,512),'landscape':(768,512),'portrait':(512,768)}
def workflow(b,seed):
    w,h=PROFILES[b.profile]
    def n(c,**kw):return {'class_type':c,'inputs':kw}
    return {'1':n('CheckpointLoaderSimple',ckpt_name=b.checkpoint),'2':n('CLIPTextEncode',text=b.prompt,clip=['1',1]),'3':n('CLIPTextEncode',text=b.negative,clip=['1',1]),'4':n('EmptyLatentImage',width=w,height=h,batch_size=1),'5':n('KSampler',model=['1',0],positive=['2',0],negative=['3',0],latent_image=['4',0],seed=seed,steps=b.steps,cfg=b.cfg,sampler_name='euler',scheduler='normal',denoise=1.0),'6':n('VAEDecode',samples=['5',0],vae=['1',2]),'7':n('SaveImage',images=['6',0],filename_prefix='GACS')}
@router.get('/health')
def health():
    try:return {'connected':True,'stats':call('/system_stats'),'models':call('/models/checkpoints')}
    except Exception as e:return {'connected':False,'error':str(e),'models':[]}
def worker(id,b):
    j=jobs[id]
    try:
        seed=b.seed if b.seed>=0 else random.randrange(2147483648)
        pid=call('/prompt',{'prompt':workflow(b,seed),'client_id':id})['prompt_id'];j.update(prompt_id=pid,state='running',seed=seed)
        start=time.monotonic()
        while time.monotonic()-start<900:
            if j.get('cancel_requested'):
                call('/queue',{'delete':[pid]});q=call('/queue')
                if not any(x[1]==pid for x in q.get('queue_running',[])):
                    j.update(state='cancelled');return
                j['cancel_requested']=False; j['discard']=True
            h=call('/history/'+pid).get(pid)
            if h:
                if j.get('discard'):j.update(state='cancelled');return
                if h.get('status',{}).get('status_str')=='error':raise RuntimeError(str(h['status'].get('messages')))
                images=[im for o in h.get('outputs',{}).values() for im in o.get('images',[])]
                if not images:raise RuntimeError('Job completed without an image')
                im=images[0];name=id+'.png'
                with urlopen(BASE+'/view?'+urlencode({k:im[k] for k in ('filename','subfolder','type')}),timeout=60) as r:data=r.read()
                if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise RuntimeError('Unexpected image format')
                (OUT/name).write_bytes(data);(OUT/(id+'.json')).write_text(json.dumps({**b.model_dump(),'seed':seed,'filename':name,'created':time.time()}),encoding='utf-8');j.update(state='done',filename=name);return
            j['elapsed']=round(time.monotonic()-start);time.sleep(2)
        raise RuntimeError('Timed out; check ComfyUI queue before retrying')
    except Exception as e:j.update(state='error',error=str(e))
@router.post('/jobs')
def submit(b:ImageRequest):
    import main
    if any(j['state']=='running' for j in main.jobs.values()):raise HTTPException(409,'Production job active')
    if b.profile not in PROFILES:raise HTTPException(400,'Invalid profile')
    try:models=call('/models/checkpoints')
    except Exception as e:raise HTTPException(503,str(e))
    if b.checkpoint not in models:raise HTTPException(400,'Checkpoint not installed')
    with lock:
        if any(j['state'] in ('queued','running') for j in jobs.values()):raise HTTPException(409,'Image job already active')
        id=str(uuid.uuid4());jobs[id]={'id':id,'state':'queued','elapsed':0};threading.Thread(target=worker,args=(id,b),daemon=True).start()
    return jobs[id]
@router.get('/jobs/{id}')
def status(id:str):
    if id not in jobs:raise HTTPException(404,'Unknown job')
    return jobs[id]
@router.post('/jobs/{id}/cancel')
def cancel(id:str):
    j=status(id)
    if j['state'] in ('queued','running'):j['cancel_requested']=True
    return j
@router.get('/gallery')
def gallery():return [{'filename':p.name,'created':p.stat().st_mtime} for p in sorted(OUT.glob('*.png'),key=lambda p:p.stat().st_mtime,reverse=True)]
@router.get('/image/{name}')
def image(name:str):
    if Path(name).name!=name or not name.endswith('.png') or not (OUT/name).is_file():raise HTTPException(404)
    return FileResponse(OUT/name,media_type='image/png')
@router.delete('/image/{name}')
def delete(name:str):
    image(name);(OUT/name).unlink();(OUT/name).with_suffix('.json').unlink(missing_ok=True);return {'ok':True}
