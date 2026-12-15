"""Private-only Drive adapter. Reads exact IDs; writes new receipt files only in the state folder."""
from io import BytesIO
from pathlib import Path
import json,os
from guardrails_check import REF, MAX_BYTES, need, Blocked

def credentials(env, name):
    from google.oauth2.credentials import Credentials
    raw=env.get(name,"")
    need(bool(raw),"protected_credential_missing")
    # Never persist or display credentials; avoid the library's implicit refresh.
    c=Credentials.from_authorized_user_info(json.loads(raw))
    need(c.valid and not c.expired,"protected_credential_not_current")
    return c

class PrivateStore:
    def __init__(self,env):
        from googleapiclient.discovery import build
        self.drive=build("drive","v3",credentials=credentials(env,"DRIVE_TOKEN_JSON"),cache_discovery=False)
        self.src=env.get("PILOT_INBOX_FOLDER","");self.dst=env.get("PILOT_STATE_FOLDER","")
        need(REF.fullmatch(self.src) and REF.fullmatch(self.dst) and self.src!=self.dst,"private_folders_invalid")
        for fid in (self.src,self.dst):
            d=self.drive.files().get(fileId=fid,fields="mimeType,trashed,shared").execute(num_retries=0)
            need(d.get("mimeType")=="application/vnd.google-apps.folder" and d.get("shared") is False and d.get("trashed") is False,"folder_not_private")
    def verify(self,fid,parent,name=None,limit=MAX_BYTES):
        need(bool(REF.fullmatch(fid)),"invalid_drive_ref")
        m=self.drive.files().get(fileId=fid,fields="id,name,size,mimeType,parents,trashed,shared").execute(num_retries=0)
        need(m.get("parents")==[parent] and m.get("trashed") is False and m.get("shared") is False,"outside_private_folder")
        need(not m.get("mimeType","").startswith("application/vnd.google-apps.") and 0<int(m.get("size",0))<=limit,"drive_file_type_or_size")
        need(name is None or m.get("name")==name,"drive_name_mismatch")
        return m
    def download(self,fid,parent,dest,name=None,limit=MAX_BYTES):
        from googleapiclient.http import MediaIoBaseDownload
        m=self.verify(fid,parent,name,limit)
        with dest.open("xb") as f:
            worker=MediaIoBaseDownload(f,self.drive.files().get_media(fileId=fid),chunksize=1024*1024)
            done=False
            while not done:
                _,done=worker.next_chunk(num_retries=0)
                need(f.tell()<=limit,"download_limit")
        need(dest.stat().st_size==int(m["size"]),"download_size_changed")
    def list_receipts(self,key):
        flt=f"'{self.dst}' in parents and trashed = false and appProperties has {{ key='pilot' and value='{key}' }}"
        r=self.drive.files().list(q=flt,fields="nextPageToken,files(id,name,shared,createdTime)",pageSize=75,orderBy="createdTime desc").execute(num_retries=0)
        need(not r.get("nextPageToken"),"too_many_state_records")
        need(all(x.get("shared") is False for x in r.get("files",[])),"state_receipts_not_private")
        return r.get("files",[])
    def create(self,key,name,typ,path):
        from googleapiclient.http import MediaFileUpload
        obj={"name":name,"parents":[self.dst],"appProperties":{"pilot":key}}
        media=MediaFileUpload(str(path),mimetype=typ,resumable=False)
        r=self.drive.files().create(body=obj,media_body=media,fields="id,parents,shared").execute(num_retries=0)
        need(r.get("parents")==[self.dst] and r.get("shared") is False and REF.fullmatch(r.get("id","")),"state_write_not_private")
        return r["id"]
    def read_json(self,receipt,tmp):
        self.download(receipt["id"],self.dst,tmp,receipt["name"],262144)
        return json.loads(tmp.read_text())
