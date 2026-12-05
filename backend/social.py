import json, uuid, io, zipfile, threading
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont, ImageOps
import visual
PLATFORMS={'YouTube':(1280,720),'TikTok':(1080,1920),'Instagram':(1080,1920),'Facebook':(1200,630),'X':(1600,900),'LinkedIn':(1200,627)}
class Content(BaseModel):
    platform:str='YouTube'
    model:str='qwen2.5:7b'
    audience:str=Field(default='General audience',max_length=300)
class Thumbnail(BaseModel):
    platform:str='YouTube'
    headline:str=Field(min_length=1,max_length=100)
    image:str=''
    theme:str='gold'
class Save(BaseModel):
    text:str=Field(max_length=30000)
def install(m):
    app=m.app
    def folder(id,platform):
        if platform not in PLATFORMS:raise HTTPException(400,'Unsupported platform')
        p=m.workspace(id)/'social'/platform;p.mkdir(parents=True,exist_ok=True);return p
    @app.get('/social/platforms')
    def platforms():return PLATFORMS
    @app.post('/projects/{id}/social/generate')
    def generate(id:str,b:Content):
        p=folder(id,b.platform);r=m.project(id)
        prompt=f'Create publishing copy in {r["language"]} for {b.platform}, audience {b.audience}. Return JSON with titles (3 alternatives), description, hashtags, keywords, caption, thumbnail_headline, thumbnail_prompt. Use accurate claims only, no invented statistics, no misleading clickbait. Thumbnail prompt in English, headline short. Topic: {r["topic"]}. Saved narration: {r["script"][:16000]}'
        raw=m.local('/api/generate',{'model':b.model,'prompt':prompt,'format':'json','stream':False,'keep_alive':0})['response']
        try:
            obj=json.loads(raw)
            if not isinstance(obj,dict):raise ValueError()
        except ValueError:raise HTTPException(502,'Invalid AI response; retry generation')
        text=json.dumps(obj,ensure_ascii=False,indent=2);(p/'content.json').write_text(text,encoding='utf-8');return {'text':text}
    @app.get('/projects/{id}/social/{platform}')
    def get(id:str,platform:str):
        p=folder(id,platform);return {'text':(p/'content.json').read_text(encoding='utf-8') if (p/'content.json').exists() else '', 'thumbnail':(p/'thumbnail.png').exists()}
    @app.post('/projects/{id}/social/{platform}/save')
    def save(id:str,platform:str,b:Save):
        p=folder(id,platform)
        try:
            if not isinstance(json.loads(b.text),dict):raise ValueError()
        except ValueError:raise HTTPException(400,'Content must be a valid JSON object')
        (p/'content.json').write_text(b.text,encoding='utf-8');return {'ok':True}
    @app.post('/projects/{id}/social/thumbnail')
    def thumbnail(id:str,b:Thumbnail):
        p=folder(id,b.platform);w,h=PLATFORMS[b.platform]
        if b.image:
            visual.image(b.image)
            with Image.open(visual.OUT/b.image) as src:im=ImageOps.fit(src.convert('RGB'),(w,h))
        else:im=Image.new('RGB',(w,h),'#14263d')
        overlay=Image.new('RGBA',(w,h),(0,0,0,0));d=ImageDraw.Draw(overlay);d.rectangle((0,int(h*.43),w,h),fill=(0,0,0,185));im=Image.alpha_composite(im.convert('RGBA'),overlay).convert('RGB');d=ImageDraw.Draw(im)
        color={'gold':'#f5cb78','white':'#ffffff','cyan':'#72e5ef'}.get(b.theme,'#f5cb78')
        import os
        for size in range(int(min(w,h)*.12),15,-3):
            try:f=ImageFont.truetype(str(Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'/'arialbd.ttf'),size)
            except OSError:f=ImageFont.truetype('DejaVuSans-Bold.ttf',size)
            lines=[];line=''
            for ch in b.headline:
                if line and d.textlength(line+ch,font=f)>w*.86:lines.append(line.strip());line=ch
                else:line+=ch
            lines.append(line.strip());text='\n'.join(lines)
            box=d.multiline_textbbox((0,0),text,font=f,spacing=8)
            if box[3]-box[1]<h*.43:break
        d.multiline_text((w*.07,h*.49),text,font=f,fill=color,spacing=8,stroke_width=1,stroke_fill='black');im.save(p/'thumbnail.png');im.save(p/'thumbnail.jpg',quality=90);return {'ok':True}
    @app.get('/projects/{id}/social/{platform}/thumbnail.png')
    def preview(id:str,platform:str):
        p=folder(id,platform)/'thumbnail.png'
        if not p.exists():raise HTTPException(404,'Thumbnail not created')
        return FileResponse(p,media_type='image/png')
    @app.get('/projects/{id}/social/{platform}/export')
    def export(id:str,platform:str):
        p=folder(id,platform);buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for name in ('content.json','thumbnail.png','thumbnail.jpg'):
                if (p/name).exists():z.write(p/name,name)
            if (p/'content.json').exists():
                obj=json.loads((p/'content.json').read_text(encoding='utf-8'));z.writestr('content.txt','\n\n'.join(k.upper()+'\n'+('\n'.join(map(str,v)) if isinstance(v,list) else str(v)) for k,v in obj.items()))
        return Response(buf.getvalue(),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="gacs-social.zip"'})
