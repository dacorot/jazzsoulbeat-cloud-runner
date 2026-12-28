"""One English Kokoro speaker per story. Equal counts after each complete pair."""
from pathlib import Path
import hashlib,re
SIDS={'Michael':6,'Sarah':3}
MODEL='10ff414106a038ce7e9e0126c6461e4dc8a86efaa89dc91d2009d69fe635e339'
BANK='a372c67b056ef0b695c375d39b99630d23fb07ad4c8d87aa32a19a62fca523ad'

def choose(text,history):
    if any(n not in SIDS for n in history):raise ValueError('HOLD: unknown narrator')
    diff=history.count('Michael')-history.count('Sarah')
    if len(history)>=2 and history[-1]==history[-2]:
        return 'Michael' if history[-1]=='Sarah' else 'Sarah'
    if diff:return 'Sarah' if diff>0 else 'Michael'
    epic=r'\b(creation|dreams?|king|kings|prophet|battle|army|miracle|moses|journey|flood|genesis 1:|david|giant|temple|exodus|walls|sea)\b'
    calm=r'\b(hope|kindness|love|mercy|parable|faith|promise|laughs?|widows?|ruth|prayer|forgive|comfort|peace|blessing|compassion|wisdom|sarah)\b'
    return 'Sarah' if len(re.findall(calm,text.lower()))>len(re.findall(epic,text.lower())) else 'Michael'

def load(folder):
    import sherpa_onnx as so
    folder=Path(folder)
    for name,expected in [('model.onnx',MODEL),('voices.bin',BANK)]:
        with (folder/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=expected:raise ValueError('HOLD: Kokoro checksum')
    config=so.OfflineTtsKokoroModelConfig(model=str(folder/'model.onnx'),voices=str(folder/'voices.bin'),tokens=str(folder/'tokens.txt'),data_dir=str(folder/'espeak-ng-data'))
    return so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(kokoro=config,num_threads=3)))
