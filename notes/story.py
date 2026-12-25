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
if not 25<=duration<=90:raise ValueError()
with wave.open('voice.wav','wb') as a:
    a.setparams((1,2,24000,0,'NONE','NONE'));a.writeframes(pcm)
Path('draft.srt').write_text(''.join(f'{i}\n{stamp(s)} --> {stamp(e)}\n{c}\n\n' for i,(s,e,c) in enumerate(cues,1)))
fonts={n:ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',n) for n in (14,16,20,24,26,32,42)}
gold='#ffdb96';white='#fff5de';mint=gold
def label(x,y,s,size,col=white):
    d.text((x,y),s,font=fonts[size],fill=col,anchor='mm')
import random
def landscape(k):
    rng=random.Random(17*j['index']+k)
    im=Image.new('RGB',(540,960));p=ImageDraw.Draw(im)
    for y in range(960):
        a=max(0,min(1,(y-100)/400))
        p.line((0,y,540,y),(int(17+232*a),int(26+139*a),int(53+47*a)))
    for _ in range(70):
        x=rng.randrange(540);y=rng.randrange(320)
        p.ellipse((x,y,x+1,y+1),gold)
    x=100+k*82;y=420-int(96*math.sin(k*.78))
    p.ellipse((x-73,y-73,x+73,y+73),'#ffdf99')
    for layer,color in enumerate(['#bc6552','#783f4a','#412c42','#151930']):
        y=474+layer*56
        p.polygon([(0,960)]+[(x,y+rng.randint(-58,25)) for x in range(0,601,60)]+[(540,960)],color)
    ink='#151930'
    for x in range(315,485,26):
        h=rng.randint(465,516)
        p.rectangle((x,h,x+27,610),'#412c42')
        p.ellipse((x,h-12,x+26,h+12),'#412c42')
        p.rectangle((x+9,h+12,x+13,h+20),gold)
    if j['index']==6:
        p.rectangle((0,540,540,960),ink)
        for _ in range(115):
            x=rng.randrange(540);y=rng.randrange(545,685)
            p.line((x,y,x+rng.randrange(25),y),'#764458',2)
        p.polygon([(157,610),(383,610),(346,640),(195,640)],'#090e20')
        p.polygon([(265,440),(265,600),(160,600)],gold)
        p.line((268,430,268,623),'#090e20',5)
    else:
        p.polygon([(350,550),(295,581),(340,606),(200,695),(400,695),(360,668),(377,617),(323,580)],'#975153')
        for x in [42,85,112,464,492]:
            h=rng.randint(351,490)
            p.ellipse((x-19,h,x+19,617),ink)
            p.rectangle((x-4,h+48,x+4,675),ink)
        for x in ([272,318] if j['index'] in (1,3,7) else [295]):
            p.ellipse((x-12,533,x+12,560),'#0b1023')
            p.polygon([(x-11,555),(x+10,555),(x+24,648),(x-25,648)],'#0b1023')
            p.line((x-10,567,x-19,637),'#ce8859',3)
    p.rectangle((0,695,540,960),ink)
    return im
scenes=[landscape(i) for i in range(5)]
fps=15
proc=sp.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r',str(fps),'-i','-','-i','voice.wav','-vf','scale=1080:1920:flags=lanczos','-c:v','libx264','-threads','3','-preset','veryfast','-crf','24','-pix_fmt','yuv420p','-af','loudnorm=I=-16:TP=-1.5:LRA=10','-ar','48000','-c:a','aac','-b:a','96k','-metadata:s:a:0','language=eng','-movflags','+faststart','draft.mp4'],stdin=sp.PIPE)
for f in range(math.ceil(duration*fps)):
    t=f/fps
    phase=t*5/duration
    k=int(phase)
    im=Image.blend(scenes[max(k-1,0)],scenes[k],min(1,(phase-k)*14))
    d=ImageDraw.Draw(im)
    label(270,77,'T A L E S   O F   T H E   B I B L E',16,gold)
    label(270,149,j['name'],32 if len(j['name'])<22 else 26)
    label(270,203,j['ref'],20,gold)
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
