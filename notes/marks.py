"""Use the private, versioned channel artwork. A wrong asset blocks export."""
from pathlib import Path
from PIL import Image
from hashlib import sha256

DIGEST={
    'chart':'b52d35795249aeff61aad9b011f88b7212b622541a89ebdea9d0293f2ff4636f',
    'story':'8f0efc1411868b85ca6a1f822d9beba9d30c15523df62dbf45157c4f474ad0a8',
}

def mark(kind):
    path=Path(__file__).resolve().parent.parent/'marks'/(kind+'.png')
    if sha256(path.read_bytes()).hexdigest()!=DIGEST[kind]:
        raise ValueError('HOLD: channel mark mismatch')
    with Image.open(path) as source:
        return source.convert('RGBA').resize((46,46),Image.Resampling.LANCZOS)
