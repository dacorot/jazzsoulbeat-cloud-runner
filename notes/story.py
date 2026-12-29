"""Build a private portrait release chart using local speech and graphics."""
import json,math,subprocess as sp,wave,re
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from marks import mark
badge=mark('story')
j=json.loads(Path('job.json').read_text())
def ff(*args):
    sp.run(['ffmpeg','-loglevel','error','-y',*args],check=True)
def stamp(t):
    ms=round(t*1000)
    return f'00:{ms//60000:02}:{ms//1000%60:02},{ms%1000:03}'
from speech import speak
from narrators import load,SIDS,choose
from phrasing import groups, timed, wrap
name=j.get('narrator') or choose(j['name']+' '+' '.join(j['lines']),[])
reading=j.get('format')=='web-reading'
if reading:
    from evergreen import reading_info
    info=reading_info([j['name'],j['ref'],' '.join(j['lines'])])
    if not info or j['source_sha256']!=info['source_sha256']:raise ValueError('HOLD: reading')
elif j.get('format')=='gemini-retelling':
    from evergreen import WEB, readings, verify_reading, scripture
    from editorial import digest, VERSION
    row, = [r for r in readings() if r[:2]==[j['name'],j['ref']]]
    verify_reading(row,scripture())
    text, = j['lines']
    if (j['source_sha256']!=WEB or j['script_sha256']!=digest(text)
            or j['policy']!='PRIVATE_ONLY' or j['editorial']!='HOLD'
            or j['review_version']!=VERSION):
        raise ValueError('HOLD: retelling')
sid=SIDS[name]
tts=load('kokoro-en-v0_19')
print('Narrator',name)
pcm=b''; cues=[]
for line in j['lines']:
    for phrase in re.split(r'(?<=[.?]) ',line):
        speak(tts,phrase,sid=sid,speed=.87 if reading else None)
        start=len(pcm)/48000
        parts=groups(phrase)
        with wave.open('line.wav') as a:
            pcm+=a.readframes(a.getnframes())
        pause=0.36 if phrase.endswith('?') else 0.24
        if reading:pause+=.18
        end=max(len(pcm)/48000+pause, start+sum(map(len,parts))/19)
        pcm+=bytes(2*round((end-len(pcm)/48000)*24000))
        cues.extend(timed(parts,start,len(pcm)/48000))
duration=len(pcm)/48000
if not 25<=duration<=90:raise ValueError()
with wave.open('voice.wav','wb') as a:
    a.setparams((1,2,24000,0,'NONE','NONE'));a.writeframes(pcm)
Path('draft.srt').write_text(''.join(f'{i}\n{stamp(s)} --> {stamp(e)}\n{c}\n\n' for i,(s,e,c) in enumerate(cues,1)))
fonts={n:ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',n) for n in (14,16,20,24,26,32,42)}
gold='#edc080';white='#fff1cd';mint=gold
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
    if j['ref'].startswith('Luke 15:1'):
        # Distant ridges and grazing terraces. The flock disperses during the search.
        for y,color in [(534,'#486868'),(588,'#274854'),(644,'#173041')]:
            p.polygon([(0,700)]+[(x,y+int(22*math.sin(x/98+y))) for x in range(0,541,10)]+[(540,700)],color)
        flock=[(80,586),(160,574),(230,610),(116,650),(343,633),(434,650),(465,569)]
        for x,y in (flock if k in (0,4) else [(416,601)] if k>=2 else []):
            for dx in (-11,10):
                p.line((x+dx,y,x+dx,y+21),ink,4)
            p.ellipse((x-25,y-16,x+23,y+13),'#ffe7bc')
            p.ellipse((x+12,y-15,x+31,y+4),ink)
            p.ellipse((x+22,y-10,x+24,y-8),gold)
        x=[273,204,344,365,291][k]
        p.ellipse((x-11,487,x+11,512),ink)
        p.polygon([(x-10,508),(x+9,508),(x+25,593),(x-24,593)],ink)
        p.line((x+29,505,x+29,596),gold,3)
        p.arc((x+16,498,x+29,512),180,360,gold,3)
    elif j['ref'].startswith('Ruth '):
        for side in (0,1):
            for n in range(20+12*k):
                x=rng.randrange(0,184)
                if side:x=540-x
                y=rng.randrange(620,695)
                tip=x+int(12*math.sin(n+k))
                p.line((x,y+28,tip,y-16),'#be7947',2)
                p.ellipse((tip-2,y-24,tip+2,y-13),gold)
    p.rectangle((0,695,540,960),ink)
    return im
scenes=[landscape(i) for i in range(5)]
fps=15
proc=sp.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r',str(fps),'-i','-','-i','voice.wav','-vf','scale=1080:1920:flags=lanczos','-c:v','libx264','-threads','3','-preset','veryfast','-crf','24','-pix_fmt','yuv420p','-af','loudnorm=I=-16:TP=-2.2:LRA=10,alimiter=limit=0.69:level=0:latency=1','-ar','48000','-c:a','aac','-b:a','96k','-metadata:s:a:0','language=eng','-movflags','+faststart','draft.mp4'],stdin=sp.PIPE)
for f in range(math.ceil(duration*fps)):
    t=f/fps
    phase=t*5/duration
    k=int(phase)
    im=Image.blend(scenes[max(k-1,0)],scenes[k],min(1,(phase-k)*14))
    d=ImageDraw.Draw(im)
    im.paste(badge,(247,15),badge)
    label(270,83,'T A L E S   O F   T H E   B I B L E',16,gold)
    label(270,149,j['name'],32 if len(j['name'])<22 else 26)
    label(270,203,j['ref'],20,gold)
    if reading:label(270,242,'WORLD ENGLISH BIBLE  ·  READING',16,gold)
    caption=next(c for s,e,c in cues if e>t)
    lines=wrap(caption,lambda text:d.textlength(text,font=fonts[26]))
    for idx,line in enumerate(lines):label(270,766+(idx-(len(lines)-1)/2)*37,line,26)
    d.line((49,865,491,865),'#334561',4);d.line((49,865,49+442*t/duration,865),mint,4)
    proc.stdin.write(im.tobytes())
proc.stdin.close()
if proc.wait():raise RuntimeError()
ff('-xerror','-i','draft.mp4','-f','null','-')
