"""Bounded-memory, narration-preserving scene effects."""
import math

def video_filter(w,h,duration,motion='zoom_in',transition='fade',seconds=.4):
    frames=max(1,math.ceil(duration*30)); t=f'min(1,on/{max(1,frames-1)})'
    z={'zoom_in':f'1+0.10*{t}','zoom_out':f'1.10-0.10*{t}','pan_left':'1.10','pan_right':'1.10','static':'1'}[motion]
    x={'pan_left':f'(iw-iw/zoom)*(1-{t})','pan_right':f'(iw-iw/zoom)*{t}'}.get(motion,'(iw-iw/zoom)/2')
    f=f"scale={w*2}:{h*2},zoompan=z='{z}':x='{x}':y='(ih-ih/zoom)/2':d=1:s={w}x{h}:fps=30,setsar=1"
    d=min(seconds,duration/3)
    if transition!='cut' and d>=1/30:
        color='white' if transition=='white' else 'black'
        f+=f',fade=t=in:st=0:d={d:.6f}:color={color},fade=t=out:st={duration-d:.6f}:d={d:.6f}:color={color}'
    return f
