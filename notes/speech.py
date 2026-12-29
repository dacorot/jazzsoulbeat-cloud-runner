from pathlib import Path
import subprocess as sp
import os

def engine():
    if os.getenv('VOICE_ENGINE')!='neural': return None
    import sherpa_onnx as so
    folder=Path('vits-piper-en_US-ljspeech-medium')
    vits=so.OfflineTtsVitsModelConfig(model=str(folder/'en_US-ljspeech-medium.onnx'),
        tokens=str(folder/'tokens.txt'),data_dir=str(folder/'espeak-ng-data'))
    return so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=vits,num_threads=2)))

def speak(tts,text,sid=0,speed=None):
    if tts is None:
        Path('line.txt').write_text(text)
        args=['-f','lavfi','-i','flite=voice=slt:textfile=line.txt','-af','atempo=0.85']
    else:
        import sherpa_onnx as so
        result=tts.generate(text,sid=sid,speed=speed if speed is not None else (.95 if sid else .98))
        if len(result.samples)<1000:raise ValueError('speech')
        so.write_wave('line_raw.wav',result.samples,result.sample_rate)
        args=['-i','line_raw.wav','-af','highpass=f=70,alimiter=limit=0.92:level=0']
    sp.run(['ffmpeg','-loglevel','error','-y',*args,'-ar','24000','-ac','1','line.wav'],check=True)
