"""Scheduled preflight, without any API keys other than the existing Drive host."""
import datetime as dt
import hashlib
import json
import os
from urllib.request import Request, urlopen

from queue_refill import prepare, require
from recovery import decide


def refill(channel, cfg, jobs, bank):
    _, status = prepare(channel, cfg, jobs)
    story = channel == 'tales'
    rows = cfg if story else cfg['lessons']
    key = (lambda x:x[1]) if story else (lambda x:x['key'])
    used = {key(x) for x in rows}
    available = [x for x in bank if key(x) not in used]
    n = status['requested']
    require(len(available) >= n, 'reserve exhausted')
    updated, result = prepare(channel, cfg, jobs, available[:n])
    require(prepare(channel, updated, jobs)[1]['requested'] == 0, 'replay')
    if len(available)-n < 4:
        print('::warning::Private reserve below four scripts')
    print('Queue verified',result['available_before'],result['available_after'])
    return updated


def renew(store, channel, config, jobs, rows, dry):
    folders = store.rows("'root' in parents and appProperties has { key='reserve' and value='private-v1' }")
    folder, = folders
    require(not folder['shared'] and not config['shared'], 'private only')
    bank, = [r for r in store.rows("'"+folder['id']+"' in parents")
             if r.get('appProperties',{}).get('bank') == channel]
    require(not bank['shared'], 'private only')
    url = 'https://www.googleapis.com/drive/v3/files/'+config['id']
    with urlopen(Request(url+'?alt=media', headers=store.headers),timeout=45) as res:
        old, tag = res.read(),res.headers.get('ETag')
    if not tag:
        with urlopen(Request(url+'?fields=id,sha256Checksum', headers=store.headers),timeout=45) as res:
            tag = res.headers.get('ETag')
            require(json.load(res)['sha256Checksum']==config['sha256Checksum'], 'metadata race')
    require(hashlib.sha256(old).hexdigest()==config['sha256Checksum'], 'stale plan')
    cfg = json.loads(old)
    pool = store.read(bank)
    updated = refill(channel, cfg, jobs, pool)
    if dry:
        # Simulate depletion on a copy, never write a test plan.
        items = cfg if channel=='tales' else cfg['lessons']
        mock = [dict(ref=x[1]) if channel=='tales' else dict(key=x['key']) for x in items[:-8]]
        require(refill(channel,cfg,mock,pool)!=cfg, 'empty rehearsal')
        print('Conditional write available',bool(tag))
        return
    if updated == cfg:
        return
    require(tag and not tag.startswith('W/'), 'no conditional update')
    def snapshot(group):
        return sorted((r['id'],r.get('sha256Checksum'),r['shared']) for r in group)
    require(snapshot(rows)==snapshot(store.rows("'"+store.parent+"' in parents")), 'inventory changed')
    payload = json.dumps(updated,ensure_ascii=False).encode()
    headers = dict(store.headers, **{'If-Match':tag,'Content-Type':'application/json'})
    target = url.replace('/drive/v3/', '/upload/drive/v3/')+'?uploadType=media'
    with urlopen(Request(target,payload,headers,method='PATCH'),timeout=45) as res:
        require(json.load(res)['id']==config['id'], 'wrong plan')
    fresh = store.get('files/'+config['id'],fields=store.fields)
    require(not fresh['shared'] and fresh['sha256Checksum']==hashlib.sha256(payload).hexdigest()
            and store.read(fresh)==updated, 'readback')


def allow(store, rows, story, mode):
    if not mode:
        return True
    channel = 'tales' if story else 'sinapsis'
    config, = [r for r in rows if r.get('appProperties',{}).get('plan')==('story1' if story else 'en01')]
    jobs = []
    for row in rows:
        p = row.get('appProperties',{})
        if (p.get('kind')=='reservation' if story else
                p.get('series')=='charts1' and p.get('part')=='job'):
            jobs.append(store.read(row))
    now = dt.datetime.now(dt.timezone.utc)
    files = [dict(id=r['id'],title=r['name'],size=r.get('size',0),created_time=r['createdTime']) for r in rows]
    state = decide(channel, now.date(), jobs, files, complete=True, active=True, busy=False, attempted=False)
    print('Delivery check',state)
    require(state in ('RECOVER','RESUME','WAIT','COVERED'), 'inventory blocked')
    if mode in ('renew','audit'):
        renew(store,channel,config,jobs,rows,mode=='audit')
        return False
    require(mode in ('primary','retry'), 'unexpected event')
    if mode=='retry' and not 18<=now.hour<=22:
        print('::warning::Outside recovery window')
        return False
    return state in ('RECOVER','RESUME')
