"""Build a private portrait release chart using local speech and graphics."""
import json,math,subprocess as sp,wave,re
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from marks import mark
badge=mark('chart')
j=json.loads(Path('job.json').read_text())
def ff(*args):
    sp.run(['ffmpeg','-loglevel','error','-y',*args],check=True)
def stamp(t):
    ms=round(t*1000)
    return f'00:{ms//60000:02}:{ms//1000%60:02},{ms%1000:03}'
from speech import engine,speak
from phrasing import groups, timed, wrap
tts=engine()
pcm=b''; cues=[]
for line in j['lines']:
    for phrase in re.split(r'(?<=[.?]) ',line):
        speak(tts,phrase)
        start=len(pcm)/48000
        parts=groups(phrase)
        with wave.open('line.wav') as a:
            pcm+=a.readframes(a.getnframes())
        pause=0.36 if phrase.endswith('?') else 0.24
        end=max(len(pcm)/48000+pause, start+sum(map(len,parts))/19)
        pcm+=bytes(2*round((end-len(pcm)/48000)*24000))
        cues.extend(timed(parts,start,len(pcm)/48000))
duration=len(pcm)/48000
if not 25<=duration<=80:raise ValueError()
with wave.open('voice.wav','wb') as a:
    a.setparams((1,2,24000,0,'NONE','NONE'));a.writeframes(pcm)
Path('draft.srt').write_text(''.join(f'{i}\n{stamp(s)} --> {stamp(e)}\n{c}\n\n' for i,(s,e,c) in enumerate(cues,1)))
fonts={n:ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',n) for n in (14,16,20,24,26,32,42)}
mint='#00DCC4';white='#F3F6FF';muted='#ADBFD9';gold='#FFBE62'
base=Image.new('RGB',(540,960),'#020B1D');d=ImageDraw.Draw(base)
def label(x,y,s,size,col=white,anchor='mm'):
    d.text((x,y),s,font=fonts[size],fill=col,anchor=anchor)
base.paste(badge,(27,37),badge)
label(85,60,' '.join(j['brand']),16,white,'lm')
label(490,60,'EXPLAINED' if 'unit' in j else 'RELEASE LOG',14,muted,'rm')
label(270,144,j['name'],42 if len(j['name'])<16 else 32)
label(270,201,j['tag'] if 'unit' in j else j['tag']+'   /   '+j['dates'][-1],20,gold)
d.rounded_rectangle((32,254,508,651),24,'#132340')
label(270,289,j.get('unit','DAYS BETWEEN RELEASES'),16,muted)
gaps=j['gaps'];peak=max(gaps)
for y in [372,474,576]:d.line((60,y,480,y),'#334561',1)
for i,caption in enumerate(j.get('labels') or [v[5:].replace('-',' / ') for v in j['dates'][1:]]):label(108+108*i,609,caption,16,white)
label(270,675,j.get('rule','GITHUB RELEASES    /    MONTH · DAY'),16,white)
# Anchor highlights to narrated quantities when the lesson supplies them.
anchors=[]
if 'unit' in j:
    labels=[v.lower() for v in j['labels']]
    for start,end,text in cues:
        words=text.lower().replace('-',' ').strip('.,?')
        if labels==['mono','stereo','4 ch','8 ch']:
            if 'stereo' in words: anchors.append((start,1))
            if 'eight channels' in words: anchors.append((start,3))
        elif labels==['5 w','10 w','15 w','30 w']:
            if 'five watt' in words: anchors.append((start,0))
            if 'double' in words: anchors.append((start,1))
            if 'thirty' in words: anchors.append((start,3))
fps=15
proc=sp.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r',str(fps),'-i','-','-i','voice.wav','-vf','scale=1080:1920:flags=lanczos','-c:v','libx264','-threads','3','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-af','loudnorm=I=-16:TP=-2.5:LRA=10,alimiter=limit=0.69:level=0:latency=1','-ar','48000','-c:a','aac','-metadata:s:a:0','language=eng','-movflags','+faststart','draft.mp4'],stdin=sp.PIPE)
for f in range(math.ceil(duration*fps)):
    t=f/fps
    im=base.copy();d=ImageDraw.Draw(im)
    active=next((idx for when,idx in reversed(anchors) if when<=t),0) if anchors else int(4*t/duration)
    for i,v in enumerate(gaps):
        x=108+108*i
        y=575-max(4,int(202*v/peak*(1-(1-min(1,max(0,t-i*.36)))**3)))
        col=gold if v==peak else mint
        if 'unit' in j and active==i:
            d.rounded_rectangle((x-44,326,x+44,636),12,outline=white,width=3)
        d.rounded_rectangle((x-31,y,x+31,580),min(9,(580-y)//2),col)
        label(x,y-23,str(v),24,col)
    caption=next(c for s,e,c in cues if e>t)
    lines=wrap(caption,lambda text:d.textlength(text,font=fonts[26]))
    for idx,line in enumerate(lines):label(270,766+(idx-(len(lines)-1)/2)*37,line,26)
    d.line((49,865,491,865),'#334561',4);d.line((49,865,49+442*t/duration,865),mint,4)
    proc.stdin.write(im.tobytes())
proc.stdin.close()
if proc.wait():raise RuntimeError()
ff('-xerror','-i','draft.mp4','-f','null','-')
