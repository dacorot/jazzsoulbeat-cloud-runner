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

if __name__=='__main__':
    try:main(sys.argv[1])
    except Exception as e:
        print(type(e).__name__,getattr(e,'code',''),e.__traceback__.tb_next.tb_lineno)
        sys.exit(1)
