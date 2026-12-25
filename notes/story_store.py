from storage import Store,call,require
from pathlib import Path
import sys,os,json,datetime

def main(mode):
    s=Store(auth_only=True)
    folders=s.rows("'root' in parents and appProperties has { key='drafts' and value='story1' }")
    if not folders and mode=='setup':
        meta=dict(name='Tales of the Bible - English previews',mimeType='application/vnd.google-apps.folder',appProperties=dict(drafts='story1'))
        folders=[call('https://www.googleapis.com/drive/v3/files?fields='+s.fields,json.dumps(meta).encode(),dict(s.headers,**{'Content-Type':'application/json'}))]
    folder,=folders
    require(folder['ownedByMe'] and not folder['shared'])
    s.parent=folder['id']
    rows=s.rows("'"+s.parent+"' in parents")
    require(all(not r['shared'] for r in rows))
    def ids(n):return s.get('files/generateIds',count=n)['ids']
    if mode=='setup':
        if not rows:s.put('episodes.json',b'[]','application/json',dict(plan='story1'),ids(1)[0])
        return
    run(s,rows,ids,mode)
def run(s,rows,ids,mode):
    def props(r):return r.get('appProperties',{})
    config,=[r for r in rows if props(r).get('plan')=='story1']
    today=datetime.date.today().isoformat()
    existing={r['id'] for r in rows}
    ledger=[s.read(r) for r in rows if props(r).get('kind')=='reservation']
    path=Path('job.json')
    if mode=='plan':
        pending=[x for x in ledger if not set(x['ids'])<=existing]
        if pending:job,=pending
        else:
            if any(x['day']==today for x in ledger):return
            queue=s.read(config)
            for i,(title,ref,script) in enumerate(queue,1):
                if not any(x['ref']==ref for x in ledger):break
            else:
                print('Queue complete')
                return
            require(len(title)<=25 and 60<len(script.split())<=145)
            uid,*pair=ids(3)
            job=dict(day=today,name=title,ref=ref,lines=[script],ids=pair,index=i)
            s.put('reservation-%02d.json'%i,json.dumps(job).encode(),'application/json',dict(kind='reservation'),uid)
        path.write_text(json.dumps(job))
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:print('ready=yes',file=f)
    else:
        job=json.loads(path.read_text())
        require(job in ledger)
        for uid,ext,mime in zip(job['ids'],['srt','mp4'],['application/x-subrip','video/mp4']):
            if uid not in existing:
                s.put('%02d - %s.%s'%(job['index'],job['name'],ext),Path('draft.'+ext).read_bytes(),mime,dict(series='story1',part=ext),uid)
        print('Delivery verified')

if __name__=='__main__':
    try:main(sys.argv[1])
    except Exception as e:
        print(type(e).__name__,getattr(e,'code',''),e.__traceback__.tb_next.tb_lineno)
        sys.exit(1)
