"""Persistent scene image cache for local cinematic production."""
import hashlib, json, time, uuid, random
from urllib.request import urlopen
from urllib.parse import urlencode
from PIL import Image, ImageOps
import visual

def prepare(scene, index, folder, b, topic, local, update, cancelled):
    folder.mkdir(exist_ok=True)
    key=hashlib.sha256(json.dumps([scene['narration'],topic,b.model,b.aspect,b.checkpoint,b.visual_style],ensure_ascii=False).encode()).hexdigest()[:20]
    image=folder/(key+'.png'); meta=folder/(key+'.json')
    if image.exists() and meta.exists():
        return image,json.loads(meta.read_text(encoding='utf-8'))['prompt']
    if cancelled(): raise InterruptedError('Cancelled')
    update('Writing visual prompt')
    prompt=local('/api/generate',{'model':b.model,'prompt':f'Write one English Stable Diffusion 1.5 image prompt, maximum 55 words, no explanation or text overlays. Style: {b.visual_style}. Topic: {topic}. Illustrate this narration: {scene["narration"]}','stream':False,'keep_alive':0,'options':{'num_predict':100}})['response'].strip()
    if not prompt: raise RuntimeError('Empty visual prompt')
    if cancelled(): raise InterruptedError('Cancelled')
    update('Generating AI image')
    profile={'16:9':'cinematic_landscape','9:16':'cinematic_portrait','1:1':'standard'}[b.aspect]
    req=visual.ImageRequest(prompt=prompt,checkpoint=b.checkpoint,profile=profile)
    seed=random.randrange(2147483648)
    with visual.lock:
        if any(j['state'] in ('queued','running') for j in visual.jobs.values()): raise RuntimeError('Image Studio is busy')
        q=visual.call('/queue')
        if q.get('queue_running') or q.get('queue_pending'): raise RuntimeError('ComfyUI is busy; retry after its queue clears')
        jid=str(uuid.uuid4()); visual.jobs[jid]={'id':jid,'state':'running','elapsed':0}
    try:
        visual.worker(jid,req)
        job=visual.jobs[jid]
        if job['state']!='done': raise RuntimeError(job.get('error','Image generation failed'))
        src=visual.OUT/job['filename']
        with Image.open(src) as im: im.verify()
        image.write_bytes(src.read_bytes())
        meta.write_text(json.dumps({'prompt':prompt,'source':job['filename']},ensure_ascii=False),encoding='utf-8')
    finally:
        if visual.jobs[jid]['state']=='running': visual.jobs[jid]['state']='error'
    if cancelled(): raise InterruptedError('Cancelled')
    return image,prompt

def fit(source,target,size):
    with Image.open(source) as im: ImageOps.fit(im.convert('RGB'),size,method=Image.Resampling.LANCZOS).save(target)
