"""Single-use regression on a fresh private QA folder. Never select live folders."""
import datetime as dt
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request,urlopen
import storage as s
import story_store
import cycle
from delivery_pair import deliver,digest

channel,stage=sys.argv[1:]
assert channel in ('chart','story')
story=channel=='story'
tag='qa-'+os.environ['GITHUB_RUN_ID']+'-'+channel
store=s.Store(auth_only=True)
api='https://www.googleapis.com/drive/v3/files'
def folder():
    return store.rows("'root' in parents and appProperties has { key='isolatedTest' and value='"+tag+"' }")
def rows():
    data=store.rows("'"+store.parent+"' in parents")
    assert all(not x['shared'] and x['parents']==[store.parent] for x in data)
    return data

if stage=='interrupt':
    assert not folder()
    meta=dict(name='Multicanal '+tag,mimeType='application/vnd.google-apps.folder',appProperties=dict(isolatedTest=tag))
    f=s.call(api+'?fields=id,ownedByMe,shared',json.dumps(meta).encode(),dict(store.headers,**{'Content-Type':'application/json'}))
    assert f['ownedByMe'] and not f['shared']
    store.parent=f['id']
    assert rows()==[]
    cfg,res,sid,vid=store.get('files/generateIds',count=4)['ids']
    job=dict(day='2026-12-26',name='QA',index=1,tag='test',ref='QA',key='lesson@test',lines=['Private test'],ids=[sid,vid])
    store.put('config.json',b'[]' if story else b'{}','application/json',dict(plan='story1' if story else 'en01'),cfg)
    store.put('job.json',json.dumps(job).encode(),'application/json',dict(kind='reservation') if story else dict(series='charts1',part='job'),res)
    Path('draft.srt').write_bytes(b'1\n00:00:00,000 --> 00:00:01,000\nPrivate test\n')
    Path('hashes').write_text(json.dumps([digest(Path('draft.'+k).read_bytes()) for k in ('srt','mp4')]))
    class Interrupted(Exception):pass
    class Sink:
        def put(self,name,data,mime,props,uid):
            assert vid==uid and mime=='video/mp4'
            # QA upload has no reviewQueue property.
            metadata=dict(id=uid,name=name,parents=[store.parent],appProperties=props)
            body=b'\r\n'.join([b'--qa-boundary',b'Content-Type: application/json',b'',json.dumps(metadata).encode(),
                                  b'--qa-boundary',b'Content-Type: video/mp4',b'',data,b'--qa-boundary--',b''])
            s.call('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart',body,
                   dict(store.headers,**{'Content-Type':'multipart/related; boundary=qa-boundary'}))
            raise Interrupted()
    try:deliver(Sink(),rows(),job,'story1' if story else 'charts1','QA')
    except Interrupted:pass
    assert {x['id'] for x in rows()}=={cfg,res,vid}
    for k in ('srt','mp4'):Path('draft.'+k).unlink()
    print('Interrupted after one private QA video')
else:
    f,=folder()
    assert f['ownedByMe'] and not f['shared']
    store.parent=f['id']
    data=rows()
    r,=[x for x in data if x['name']=='job.json']
    job=store.read(r)
    sid,vid=job['ids']
    now=dt.datetime(2026,12,27,1,10,tzinfo=dt.timezone.utc)
    def allowed():
        with patch.object(cycle.dt,'datetime') as clock:
            clock.now.return_value=now
            return cycle.allow(store,rows(),story,'retry')
    if stage=='resume':
        assert len(data)==3 and allowed()
        class OnlyCaption:
            def read(self,row):return store.read(row)
            def put(self,name,body,mime,props,uid):
                assert uid==sid and mime=='application/x-subrip'
                store.put(name,body,mime,props,uid)
        if story:
            story_store.run(OnlyCaption(),data,None,'plan')
        else:
            store.rows_in_folder=data
            assert s.plan(store)==job
            assert deliver(OnlyCaption(),data,job,'charts1','QA',planning=True)
        assert not Path('job.json').exists()
    assert not allowed()
    final=rows()
    assert len(final)==4
    for uid,h in zip([sid,vid],json.loads(Path('hashes').read_text())):
        item,=[x for x in final if x['id']==uid]
        with urlopen(Request(api+'/'+uid+'?alt=media',headers=store.headers),timeout=30) as response:
            assert digest(response.read())==h==item['sha256Checksum']
    print('PASS',channel,stage,'one video, one caption, byte-exact, no duplicate')
