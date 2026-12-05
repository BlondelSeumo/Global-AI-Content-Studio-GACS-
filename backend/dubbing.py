"""Create independent localized projects from a saved source storyboard."""
import json, shutil, uuid, re
from pydantic import BaseModel, Field
from fastapi import HTTPException
VOICES={'English':'en-US-GuyNeural','French':'fr-FR-HenriNeural','German':'de-DE-KatjaNeural','Spanish':'es-ES-ElviraNeural','Portuguese':'pt-BR-FranciscaNeural','Arabic':'ar-SA-ZariyahNeural','Chinese':'zh-CN-XiaoxiaoNeural','Russian':'ru-RU-SvetlanaNeural','Italian':'it-IT-ElsaNeural','Japanese':'ja-JP-NanamiNeural'}
class DubRequest(BaseModel):
    languages:list[str]=Field(min_length=1,max_length=10)
    render:bool=False
    settings:dict=Field(default_factory=dict)

def install(m):
    @m.app.get('/dubbing/languages')
    def languages():return VOICES
    @m.app.post('/projects/{id}/dub')
    def start(id:str,req:DubRequest):
        source=m.project(id); p=m.workspace(id)
        langs=list(dict.fromkeys(req.languages))
        if any(x not in VOICES or x==source['language'] for x in langs):raise HTTPException(400,'Choose supported languages different from source')
        b=m.Build(**req.settings)
        board=m.editor_get(id) or m.scenes(source['script'],max(10,round(b.scene_seconds*2.5)))
        if not board:raise HTTPException(400,'Save narration or storyboard first')
        with m.lock:
            if any(j['state']=='running' for j in m.jobs.values()):raise HTTPException(409,'Another job is running')
            m.jobs[id]={'state':'running','stage':'Starting localization','progress':0,'started':m.time.time(),'localized':[]}
            m.threading.Thread(target=worker,args=(id,source,p,board,langs,b,req.render),daemon=True).start()
        return m.jobs[id]
    def worker(id,source,p,board,langs,b,render_now):
        job=m.jobs[id]
        try:
            for k,lang in enumerate(langs):
                translated=[]
                for i,s in enumerate(board):
                    if job.get('cancel_requested'):raise InterruptedError()
                    job.update(stage=f'Translating {lang}: {i+1}/{len(board)}',progress=int(100*(k+.65*i/len(board))/len(langs)))
                    prompt='Translate the following JSON title and narration into '+lang+'. Preserve facts and meaning, use natural spoken language, do not add commentary. Return JSON with title and narration only. '+json.dumps({x:s[x] for x in ('title','narration')},ensure_ascii=False)
                    raw=m.local('/api/generate',{'model':b.model,'prompt':prompt,'format':'json','stream':False,'keep_alive':0})['response']
                    t=json.loads(raw)
                    if not all(isinstance(t.get(x),str) and t[x].strip() for x in ('title','narration')):raise ValueError('Invalid translation response')
                    translated.append({**s,'title':t['title'],'narration':t['narration']})
                child=str(uuid.uuid4()); dest=m.ROOT/'projects'/child; dest.mkdir(parents=True); (dest/'scene_images').mkdir()
                for s in translated:
                    name=s.get('image')
                    if name and re.fullmatch(r'[a-f0-9]{20}\.png',name) and (p/'scene_images'/name).is_file():shutil.copy2(p/'scene_images'/name,dest/'scene_images'/name)
                    else:s['image']=None
                    s.pop('duration',None);s.pop('status',None)
                script='\n\n'.join('# '+s['title']+'\n'+s['narration'] for s in translated)
                for name in ('edited_storyboard.json','storyboard.json'):(dest/name).write_text(json.dumps(translated,ensure_ascii=False,indent=2),encoding='utf-8')
                with m.db() as c:c.execute('INSERT INTO projects VALUES (?,?,?,?,?)',(child,source['topic']+' ['+lang+']',lang,source['minutes'],script))
                job['localized'].append({'id':child,'language':lang,'voice':VOICES[lang]})
                if render_now:
                    m.jobs[child]={'state':'running','started':m.time.time(),'progress':0}
                    try:
                        def update(stage,progress):
                            if job.get('cancel_requested'):raise InterruptedError()
                            job.update(stage=f'{lang}: {stage}',progress=int(100*(k+.65+.35*progress/100)/len(langs)))
                        m.render(child,script,b.model_copy(update={'edited':True,'engine':'edge','voice':VOICES[lang],'ai_images':False}),update)
                        m.jobs[child].update(state='done',progress=100,stage='Completed')
                    except Exception:
                        m.jobs[child].update(state='error',stage='Dubbing interrupted or failed');raise
                    finally:m.jobs[child]['ended']=m.time.time()
            job.update(state='done',stage='Localization completed',progress=100)
        except InterruptedError:job.update(state='cancelled',stage='Cancelled; completed projects retained')
        except Exception as e:job.update(state='error',stage=str(getattr(e,'detail',e)))
        finally:job['ended']=m.time.time()
