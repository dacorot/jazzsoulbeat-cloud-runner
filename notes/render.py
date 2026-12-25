"""Build a private portrait release chart using local speech and graphics."""
import json,math,subprocess as sp,wave,re
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
j=json.loads(Path('job.json').read_text())
def ff(*args):
    sp.run(['ffmpeg','-loglevel','error','-y',*args],check=True)
def stamp(t):
    ms=round(t*1000)
    return f'00:{ms//60000:02}:{ms//1000%60:02},{ms%1000:03}'
from speech import engine,speak
tts=engine()
pcm=b''; cues=[]
for line in j['lines']:
    for phrase in re.split(r'(?<=[.?]) ',line):
        speak(tts,phrase)
        start=len(pcm)/48000
        with wave.open('line.wav') as a:pcm+=a.readframes(a.getnframes())+bytes(14400 if phrase.endswith('?') else 9200)
        end=len(pcm)/48000
        words=phrase.split();n=math.ceil(len(words)/6)
        for k in range(n):
            lo=round(len(words)*k/n);hi=round(len(words)*(k+1)/n)
            cues.append((start+(end-start)*lo/len(words),start+(end-start)*hi/len(words),' '.join(words[lo:hi])))
duration=len(pcm)/48000
if not 25<=duration<=80:raise ValueError()
with wave.open('voice.wav','wb') as a:
    a.setparams((1,2,24000,0,'NONE','NONE'));a.writeframes(pcm)
Path('draft.srt').write_text(''.join(f'{i}\n{stamp(s)} --> {stamp(e)}\n{c}\n\n' for i,(s,e,c) in enumerate(cues,1)))
fonts={n:ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',n) for n in (14,16,20,24,26,32,42)}
mint='#5EF3D5';white='#F3F6FF';muted='#ADBFD9';gold='#FFBE62'
base=Image.new('RGB',(540,960),'#0A1427');d=ImageDraw.Draw(base)
def label(x,y,s,size,col=white,anchor='mm'):
    d.text((x,y),s,font=fonts[size],fill=col,anchor=anchor)
label(48,60,' '.join(j['brand']),16,mint,'lm')
label(490,60,'EXPLAINED' if 'unit' in j else 'RELEASE LOG',14,muted,'rm')
label(270,144,j['name'],42 if len(j['name'])<16 else 32)
label(270,201,j['tag'] if 'unit' in j else j['tag']+'   /   '+j['dates'][-1],20,gold)
d.rounded_rectangle((32,254,508,651),24,'#132340')
label(270,289,j.get('unit','DAYS BETWEEN RELEASES'),16,muted)
gaps=j['gaps'];peak=max(gaps)
for y in [372,474,576]:d.line((60,y,480,y),'#334561',1)
for i,caption in enumerate(j.get('labels') or [v[5:].replace('-',' / ') for v in j['dates'][1:]]):label(108+108*i,609,caption,14,muted)
label(270,675,j.get('rule','GITHUB RELEASES    /    MONTH · DAY'),14,muted)
fps=15
proc=sp.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r',str(fps),'-i','-','-i','voice.wav','-vf','scale=1080:1920:flags=lanczos','-c:v','libx264','-threads','3','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-af','loudnorm=I=-16:TP=-1.5:LRA=10','-ar','48000','-c:a','aac','-metadata:s:a:0','language=eng','-movflags','+faststart','draft.mp4'],stdin=sp.PIPE)
for f in range(math.ceil(duration*fps)):
    t=f/fps
    im=base.copy();d=ImageDraw.Draw(im)
    for i,v in enumerate(gaps):
        x=108+108*i
        y=575-max(4,int(202*v/peak*(1-(1-min(1,max(0,t-i*.36)))**3)))
        col=gold if v==peak else mint
        if 'unit' in j and int(4*t/duration)==i:
            d.rounded_rectangle((x-44,326,x+44,636),12,outline=white,width=2)
        d.rounded_rectangle((x-31,y,x+31,580),min(9,(580-y)//2),col)
        label(x,y-23,str(v),24,col)
    caption=next(c for s,e,c in cues if e>t)
    lines=['']
    for w in caption.split():
        s=(lines[-1]+' '+w).strip()
        if d.textlength(s,font=fonts[26])>444:lines.append(w)
        else:lines[-1]=s
    for idx,line in enumerate(lines):label(270,766+(idx-(len(lines)-1)/2)*37,line,26)
    d.line((49,865,491,865),'#334561',4);d.line((49,865,49+442*t/duration,865),mint,4)
    proc.stdin.write(im.tobytes())
proc.stdin.close()
if proc.wait():raise RuntimeError()
ff('-xerror','-i','draft.mp4','-f','null','-')
