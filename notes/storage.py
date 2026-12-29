"""Owner-only storage with one designated MP4 reader. No public artifacts or private metadata in job output."""
from delivery_pair import deliver
import os,json,sys,hashlib,datetime as dt,re
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError

def require(ok):
    if not ok: raise ValueError()

def call(url,body=None,headers=None):
    with urlopen(Request(url,body,headers or {}),timeout=45) as r:
        return json.load(r)

READER_PIN='65181be3f51a50c38091d6370101a71694e68d55843b78176f080c7bc99ebe33'

def reader_ok(address):
    return bool(re.fullmatch(r'[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com',address)
                and hashlib.sha256(address.encode()).hexdigest()==READER_PIN)

def private(item):
    require(item['ownedByMe'])
    if not item['shared']:return
    require(item.get('mimeType')=='video/mp4')
    acl=item['permissions']
    others=[p for p in acl if p['role']!='owner']
    require(len(acl)==2 and len(others)==1)
    other=others[0]
    require(other['role']=='reader' and other['type']=='user' and reader_ok(other.get('emailAddress','')))

def private_folders(store, key, value):
    # appProperties are private to the Drive application and survive folder moves.
    require((key,value) in {('drafts','en01'),('drafts','story1'),('reserve','private-v1')})
    rows=store.rows("mimeType='application/vnd.google-apps.folder' and appProperties has { key='%s' and value='%s' }"%(key,value))
    require(len(rows)<=1)
    for r in rows:
        require(r['ownedByMe'] and not r['shared'] and not r['trashed']
                and r['mimeType']=='application/vnd.google-apps.folder'
                and r['appProperties'].get(key)==value)
    return rows

class Store:
    fields='id,name,size,createdTime,shared,ownedByMe,appProperties,md5Checksum,sha256Checksum,parents,trashed,mimeType,permissions(type,role,emailAddress)'
    def __init__(self,auth_only=False):
        cfg=json.loads(os.environ['DRIVE_TOKEN_JSON'])
        form={k:cfg[k] for k in ('client_id','client_secret','refresh_token')}
        data=urlencode(dict(form,grant_type='refresh_token',scope='https://www.googleapis.com/auth/drive.file')).encode()
        token=call('https://oauth2.googleapis.com/token',data)['access_token']
        self.headers={'Authorization':'Bearer '+token}
        quota=self.get('about',fields='storageQuota')['storageQuota']
        require(int(quota['limit'])-int(quota['usage'])>=256*1024**2)
        if auth_only:return
        folder,=private_folders(self,'drafts','en01')
        self.parent=folder['id']
        self.rows_in_folder=self.rows("'"+self.parent+"' in parents")
    def inventory_rows(self):
        """GET metadata only, with the existing grant. Never replace writer credentials."""
        cfg = json.loads(os.environ['DRIVE_TOKEN_JSON'])
        form = {k: cfg[k] for k in ('client_id', 'client_secret', 'refresh_token')}
        data = urlencode(dict(form, grant_type='refresh_token')).encode()
        existing = call('https://oauth2.googleapis.com/token', data)
        scopes = {v.split('/')[-1] for v in existing.get('scope', '').split()}
        if scopes and not scopes.intersection({'drive', 'drive.readonly', 'drive.metadata',
                                               'drive.metadata.readonly'}):
            raise ValueError('HOLD existing grant restricted to app-visible files')
        headers = {'Authorization': 'Bearer ' + existing['access_token']}
        query = "'" + self.parent + "' in parents and trashed=false and name contains '2027-'"
        rows = []
        page = None
        while True:
            params = dict(q=query, fields='nextPageToken,incompleteSearch,files(id,name,size,ownedByMe,shared,trashed,sha256Checksum)', pageSize=100)
            if page:
                params['pageToken'] = page
            result = call('https://www.googleapis.com/drive/v3/files?' + urlencode(params),
                          headers=headers)
            require(not result.get('incompleteSearch'))
            rows.extend(result['files'])
            page = result.get('nextPageToken')
            if not page:
                return rows

    def get(self,path,**params):
        return call('https://www.googleapis.com/drive/v3/'+path+'?'+urlencode(params),headers=self.headers)
    def rows(self,q):
        items=[]; page=None
        while True:
            params=dict(q=q+' and trashed=false',fields='nextPageToken,incompleteSearch,files('+self.fields+')',pageSize=100)
            if page:params['pageToken']=page
            r=self.get('files',**params)
            require(not r.get('incompleteSearch'))
            for item in r['files']:
                private(item)
                items.append(item)
            page=r.get('nextPageToken')
            if not page:return items
    def grant(self,item,reader):
        private(item)
        require(reader_ok(reader) and item['mimeType']=='video/mp4' and item['parents']==[self.parent])
        if item['shared']:return
        url='https://www.googleapis.com/drive/v3/files/'+item['id']+'/permissions?sendNotificationEmail=false'
        call(url,json.dumps(dict(type='user',role='reader',emailAddress=reader)).encode(),
             dict(self.headers,**{'Content-Type':'application/json'}))
        fresh=self.get('files/'+item['id'],fields=self.fields)
        private(fresh)
        require(fresh['shared'])

    def sync_readers(self):
        config,=[r for r in self.rows_in_folder if r.get('appProperties',{}).get('plan')=='en01']
        reader=self.read(config).get('mp4_reader')
        if not reader:return
        require(reader_ok(reader))
        present={r['id'] for r in self.rows_in_folder}
        for row in self.rows_in_folder:
            props=row.get('appProperties',{})
            if 'pair' in props and props.get('captionId') not in present:continue
            if props.get('series') in ('charts1','voice02') and props.get('part')=='mp4':
                self.grant(row,reader)

    def read(self,item):
        return self.get('files/'+item['id'],alt='media')
    def put(self,name,body,mime,props,uid):
        require(len(body)<5*1024**2)
        meta=dict(id=uid,name=name,parents=[self.parent],appProperties=props)
        if mime=="video/mp4" and props.get("series")!="story1":
            meta['properties']={'reviewQueue':'english-chart-v1',
                                'reviewDigest':hashlib.sha256(body).hexdigest()}
        parts=[b'--file-boundary',b'Content-Type: application/json',b'',json.dumps(meta).encode(),
               b'--file-boundary',('Content-Type: '+mime).encode(),b'',body,b'--file-boundary--',b'']
        try:
            call('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart',b'\r\n'.join(parts),
                 dict(self.headers,**{'Content-Type':'multipart/related; boundary=file-boundary'}))
        except HTTPError as exc:
            if exc.code!=409: raise
        row=self.get('files/'+uid,fields=self.fields)
        require(row['ownedByMe'] and not row['shared'] and not row['trashed'] and row['parents']==[self.parent]
                and row['appProperties']==props and row['md5Checksum']==hashlib.md5(body).hexdigest())
        if mime in ("video/mp4","application/x-subrip") or props.get("kind")=="story_review":
            require(row["id"]==uid and int(row["size"])==len(body)
                    and row.get("sha256Checksum")==hashlib.sha256(body).hexdigest())
            print("Private upload verified by ID, size and SHA-256",mime)

def proposal(project,seen,brand):
    repo,name,voice,hook,detail=project
    require(re.fullmatch(r'[\w.-]+/[\w.-]+',repo))
    releases=call('https://api.github.com/repos/'+repo+'/releases?per_page=50')
    rows=sorted([r for r in releases if not r['draft'] and not r['prerelease'] and r['published_at']
                 and re.fullmatch(r'[vV]?\d+\.\d+(?:\.\d+)?(?:-stable)?',r['tag_name'])],
                 key=lambda r:r['published_at'],reverse=True)[:5]
    if len(rows)<5:return
    key=repo+'@'+rows[0]['tag_name']
    if key in seen:return
    days=[dt.date.fromisoformat(r['published_at'][:10]) for r in reversed(rows)]
    if (dt.datetime.now(dt.timezone.utc).date()-days[-1]).days>120:return
    gaps=[(b-a).days for a,b in zip(days,days[1:])]
    if not max(gaps):return
    tag=rows[0]['tag_name']
    version=' point '.join(re.findall(r'\d+',tag))
    lines=[hook,detail,f"Take {voice}, version {version}. Look at the dates of five stable releases on Git Hub. Each bar shows the wait between two releases.",
           f"The shortest gap was {min(gaps)} days. The longest was {max(gaps)} days. A longer wait does not tell us how big the update was. Check the release notes before upgrading."]
    return dict(key=key,brand=brand,name=name,tag=tag,lines=lines,gaps=gaps,dates=list(map(str,days)),sources=[r['html_url'] for r in rows])

def choose(cfg,history,day):
    seen={h['key'] for h in history}
    last={h['key'].split('@')[0]:h['day'] for h in history}
    lessons=[l for l in cfg.get('lessons',[]) if l['key'] not in seen]
    if lessons and (not history or 'unit' not in history[-1]):
        return dict(lessons[0],brand=cfg['brand'])
    for p in sorted(cfg['projects'],key=lambda x:last.get(x[0],''))[:12]:
        if p[0] in last and (dt.date.fromisoformat(day)-dt.date.fromisoformat(last[p[0]])).days<30:continue
        try: job=proposal(p,seen,cfg['brand'])
        except HTTPError as e:
            if e.code==404:continue
            if not lessons or e.code not in (403,408,429,500,502,503,504):raise
            print("::warning::Release feed unavailable, using queued lesson")
            break
        except (URLError,TimeoutError,ConnectionError):
            if not lessons:raise
            print("::warning::Release feed offline, using queued lesson")
            break
        if job:return job
    if lessons:return dict(lessons[0],brand=cfg['brand'])

def plan(store):
    records=[r for r in store.rows_in_folder if r.get('appProperties',{}).get('series')=='charts1']
    by_id={r['id']:r for r in records}
    history=[store.read(r) for r in records if r['appProperties']['part']=='job']
    history.sort(key=lambda h:(h['day'],h.get('extra',False)))
    for job in history:
        if not all(i in by_id for i in job['ids']):return job
    day=dt.datetime.now(dt.timezone.utc).date().isoformat()
    extra=os.getenv('EXTRA_PREVIEW')=='true'
    if history and history[-1]['day']>day:return
    if any(h['day']==day and (not extra or h.get('extra')) for h in history):return
    config,=[r for r in store.rows_in_folder if r.get('appProperties',{}).get('plan')=='en01']
    from cycle import effective
    cfg=effective(store,"sinapsis",config,history) if os.getenv("CYCLE") else store.read(config)
    job=choose(cfg,history,day)
    if job:
        require(len(job['gaps'])==4 and max(job['gaps'])>0)
        if 'unit' in job:require(len(job['labels'])==4)
        uid,*ids=store.get('files/generateIds',count=3)['ids']
        job.update(day=day,ids=ids,extra=extra)
        store.put(day+' - '+job['name']+' sources.json',json.dumps(job,indent=2).encode(),'application/json',dict(series='charts1',part='job'),uid)
        return job

def main():
    store=Store()
    if sys.argv[1]=='sync':
        store.sync_readers()
        print('Reader permissions checked')
    elif sys.argv[1]=='plan':
        from semester import covered
        if covered('sinapsis', store.rows_in_folder, reader=lambda: store.inventory_rows()):return
        from cycle import allow
        if not allow(store,store.rows_in_folder,False,os.getenv('CYCLE')):return
        store.sync_readers()
        job=plan(store)
        if job:
            if deliver(store,store.rows_in_folder,job,'charts1', job['day']+' - '+job['name']+' '+job['tag'], planning=True):
                Store().sync_readers()
                return
            Path('job.json').write_text(json.dumps(job))
            with open(os.environ['GITHUB_OUTPUT'],'a') as out: print('ready=yes',file=out)
        else:print('No new work')
    else:
        job=json.loads(Path('job.json').read_text())
        require(any(r['appProperties'].get('part')=='job' and store.read(r)==job for r in store.rows_in_folder if r.get('appProperties',{}).get('series')=='charts1'))
        deliver(store,store.rows_in_folder,job,'charts1', job['day']+' - '+job['name']+' '+job['tag'])
        Store().sync_readers()
        print('Private delivery verified')

if __name__=='__main__':
    try:main()
    except Exception as e:
        print('Check failed',type(e).__name__,getattr(e,'code',''),e.__traceback__.tb_next.tb_lineno)
        sys.exit(1)
