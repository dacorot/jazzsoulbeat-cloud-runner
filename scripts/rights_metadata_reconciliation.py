#!/usr/bin/env python3
"""Metadata-only rights reconciliation; never opens audio bytes or approves rights."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
REQUIRED=("title","author","source_catalog","official_individual_url","official_download_url","license_url","attribution_exact","permission_commercial_monetization","composition_rights","recording_master_rights","sync_rights","commercial_monetization","content_id","sha256","duration_seconds")
PENDING=("PENDING","NOT_SPECIFIED","UNKNOWN","")
def row_status(row:dict)->tuple[str,list[str]]:
    missing=[]
    for field in REQUIRED:
        value=row.get(field)
        if value is None or str(value).strip().upper() in PENDING or "PENDING" in str(value).upper():
            missing.append(field)
    if len(str(row.get("sha256",""))) != 64:
        missing.append("sha256_format")
    return ("INCOMPLETE" if missing else "CANDIDATE_NOT_APPROVED"), sorted(set(missing))
def reconcile(rows:list[dict])->dict:
    seen={}
    results=[]
    for index,row in enumerate(rows):
        status,missing=row_status(row)
        identity="|".join(str(row.get(k,"")).strip().casefold() for k in ("title","author","official_individual_url"))
        duplicate=identity in seen and identity.strip("|")
        if duplicate:
            status="DUPLICATE_IDENTITY"
            missing.append("duplicate_of_index_"+str(seen[identity]))
        elif identity.strip("|"):
            seen[identity]=index
        results.append({"index":index,"title":row.get("title"),"status":status,"missing":sorted(set(missing))})
    return {"schema_version":1,"mode":"metadata_only","audio_bytes_opened":False,"approval_count":0,"eligible_count":0,"rows":results,"counts":{s:sum(1 for r in results if r["status"]==s) for s in ("INCOMPLETE","CANDIDATE_NOT_APPROVED","DUPLICATE_IDENTITY")},"verdict":"NOT READY"}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--input",type=Path,required=True); p.add_argument("--output",type=Path,required=True); a=p.parse_args()
    data=json.loads(a.input.read_text(encoding="utf-8")); result=reconcile(data.get("audio_files",data if isinstance(data,list) else []))
    a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"verdict":result["verdict"],"counts":result["counts"],"audio_bytes_opened":False}))
if __name__=="__main__": main()
