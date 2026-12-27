"""Keep the original captions in private Drive metadata on the reserved video."""
import base64
import hashlib
import json
from pathlib import Path
import zlib


def check(ok):
    if not ok:
        raise ValueError("Unverified delivery pair")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def binding(job, video_hash, captions):
    return digest(json.dumps(job, sort_keys=True).encode() + video_hash.encode() + captions)


def original_captions(row, job, series):
    sid, vid = job['ids']
    check(row['id'] == vid)
    props = row['appProperties']
    check(props['series'] == series and props['part'] == 'mp4')
    check(props['captionId'] == sid)
    count = int(props['chunks'])
    check(1 <= count <= 25)
    packed = ''.join(props['c%d' % i] for i in range(count))
    captions = zlib.decompress(base64.b64decode(packed, validate=True))
    check(binding(job, row['sha256Checksum'], captions) == props['pair'])
    return captions


def verify_completed(rows, jobs, series):
    """Verify paired files before counting them. Legacy videos lack a binding."""
    files = {row['id']:row for row in rows}
    for job in jobs:
        sid, vid = job['ids']
        if vid not in files:
            continue
        props = files[vid].get('appProperties', {})
        if not any(key in props for key in ('pair','chunks','captionId')):
            continue
        captions = original_captions(files[vid], job, series)
        if sid in files:
            check(files[sid]['sha256Checksum'] == digest(captions))


def deliver(store, rows, job, series, stem, planning=False):
    sid, vid = job['ids']
    check(sid and vid and sid != vid)
    lookup = {r['id']: r for r in rows}
    check(len(lookup) == len(rows))
    if vid in lookup:
        row = lookup[vid]
        captions = original_captions(row, job, series)
    else:
        # Older SRT-only deliveries cannot safely be paired with a new voice.
        check(sid not in lookup)
        if planning:
            return False
        captions = Path('draft.srt').read_bytes()
        video = Path('draft.mp4').read_bytes()
        check(captions and video)
        packed = base64.b64encode(zlib.compress(captions)).decode()
        chunks = [packed[i:i+110] for i in range(0, len(packed), 110)]
        check(len(chunks) <= 25)
        props = dict(series=series, part='mp4', chunks=str(len(chunks)), captionId=sid,
                     pair=binding(job, digest(video), captions))
        props.update({'c%d' % i: chunk for i, chunk in enumerate(chunks)})
        store.put(stem+'.mp4', video, 'video/mp4', props, vid)
    if sid not in lookup:
        store.put(stem+'.srt', captions, 'application/x-subrip',
                  dict(series=series, part='srt'), sid)
    else:
        check(lookup[sid]['sha256Checksum'] == digest(captions))
    return True
