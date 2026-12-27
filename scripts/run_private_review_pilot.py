"""Manual review pilot. No production-library scan or normal production gateway override."""
from __future__ import annotations
import argparse,hashlib,json,os,re,sys,tempfile
from datetime import datetime,timezone
from pathlib import Path
from guardrails_check import Blocked, need, approved_manifest, runtime, digest, SHA
from eval_gatekeeper import inspect_track, inspect_scene, final_report, run
from pilot_private_store import PrivateStore, credentials

ROOT=Path(__file__).resolve().parents[1]
STATE_LIMIT=2
CHANNEL="UC2M2zNPkKenofTevUDjJYXw"
FADE=2.5

def policy_digest():
    scope=[
        *sorted((ROOT/".codex/skills/jazz-soul-beat").rglob("*.md")),
        *[ROOT/"scripts"/n for n in ("guardrails_check.py","eval_gatekeeper.py","pilot_private_store.py","run_private_review_pilot.py")],
        ROOT/"config/private_agent_release.json",
    ]
    need(len(scope)==9 and all(p.is_file() for p in scope),"skill_contract_missing")
    return hashlib.sha256("".join(digest(p) for p in scope).encode()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()

def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True)+"\n")

def render(dest, scene, tracks, durations):
    f=";".join(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-17:TP=-2:LRA=9,aresample=48000[a{i}]" for i in range(3))
    f+=";[a0][a1]acrossfade=d=2.5:c1=qsin:c2=qsin[x];[x][a2]acrossfade=d=2.5:c1=qsin:c2=qsin[a]"
    cmd=["ffmpeg","-nostdin","-v","error","-xerror","-n","-filter_complex_threads","2"]
    for p in tracks:cmd+=["-i",str(p)]
    cmd+=["-loop","1","-framerate","24","-i",str(scene),"-filter_complex",f,"-map","3:v:0","-map","[a]","-shortest","-map_metadata","-1","-map_chapters","-1","-metadata","title=Jazz Soul Beat Private Review Pilot","-vf","setsar=1","-c:v","libx264","-threads","4","-preset","veryfast","-tune","stillimage","-crf","21","-maxrate","1800k","-bufsize","3600k","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(dest)]
    run(cmd,2100)
    return sum(durations)-2*FADE,[durations[0]-FADE/2,durations[0]+durations[1]-FADE*1.5]

def youtube_private(path,report,manifest,env):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    need(report.get("decision")=="PASS" and report.get("artifact_sha256")==digest(path) and report.get("manifest_sha256")==env.get("PILOT_MANIFEST_SHA256"),"upload_evidence_mismatch")
    need(manifest["privacy"]=="private" and manifest["budget_usd"]==0,"forbidden_upload")
    y=build("youtube","v3",credentials=credentials(env,"YOUTUBE_TOKEN_JSON"),cache_discovery=False)
    ids={t.get("id") for t in y.channels().list(part="id",mine=True).execute(num_retries=0).get("items",[])}
    need(ids=={CHANNEL},"wrong_youtube_channel")
    credits="\n".join(f'{t["title"]}: {t["license"]["attribution"]}\n{t["source_url"]} | {t["license"]["url"]}' for t in [*manifest["tracks"],manifest["scene"]])
    body={"snippet":{"title":"Jazz Soul Beat | Private Review Pilot","description":"Three-track private review pilot. Not a full-length release.\n\n"+credits,"categoryId":"10"},
          "status":{"privacyStatus":"private","selfDeclaredMadeForKids":False,"containsSyntheticMedia":True}}
    need(len(body["snippet"]["description"])<=4900,"credits_exceed_limit")
    m=MediaFileUpload(str(path),mimetype="video/mp4",chunksize=8*1024*1024,resumable=True)
    req=y.videos().insert(part="snippet,status",body=body,media_body=m)
    response=None
    while response is None:
        _,response=req.next_chunk(num_retries=0)
    video_id=response.get("id","")
    need(bool(re.fullmatch(r"[A-Za-z0-9_-]{11}",video_id)) and response.get("status",{}).get("privacyStatus")=="private","private_upload_unconfirmed")
    rows=y.videos().list(part="status,snippet",id=video_id).execute(num_retries=0).get("items",[])
    need(len(rows)==1 and rows[0].get("id")==video_id and rows[0].get("status",{}).get("privacyStatus")=="private" and rows[0].get("snippet",{}).get("channelId")==CHANNEL,"private_readback_failed")
    return video_id

def execute(env,tmp,action):
    runtime(env)
    key=env["PILOT_MANIFEST_SHA256"]
    policy=policy_digest()
    pin=json.loads((ROOT/"config/private_agent_release.json").read_text())
    need(pin["repository"]=="dacorot/jazzsoulbeat-agent" and re.fullmatch(r"[0-9a-f]{40}",pin["sha"]),"agent_pin_invalid")
    actual=run(["git","-C",env["PILOT_AGENT_CHECKOUT"],"rev-parse","HEAD"],10)[0].strip()
    need(actual==pin["sha"],"agent_checkout_not_reviewed")
    store=PrivateStore(env)
    state=store.list_receipts(key)
    existing={x["name"]:x for x in reversed(state)}
    if "upload_confirmed.json" in existing:
        return "already_uploaded_private"
    need("upload_intent.json" not in existing,"upload_outcome_unknown_no_retry")
    history=[]
    if "feedback_loop.jsonl" in existing:
        dest=tmp/"feedback-previous.jsonl"
        item=existing["feedback_loop.jsonl"]
        store.download(item["id"],store.dst,dest,item["name"],262144)
        history=[json.loads(l) for l in dest.read_text().splitlines() if l.strip()]
    phase="admission"
    def checkpoint(which,status="PASS",**kw):
        f=tmp/"job_state.json"
        write(f,{"manifest_sha256":key,"phase":which,"status":status,"timestamp":utc(),"agent_sha":pin["sha"],"policy_sha256":policy,**kw})
        return store.create(key,"job_state.json","application/json",f)
    def persist_feedback(exc):
        code=exc.code if isinstance(exc,Blocked) else "external_or_runtime_error"
        adj={"admission":"validate the exact protected manifest and private source custody",
             "input_eval":"replace only the rejected asset or correct its bound evidence",
             "render":"check bounded FFmpeg limits and verified inputs",
             "final_eval":"fix the mix or join defect and recheck all output",
             "export":"confirm private state storage before repeating",
             "private_upload":"reconcile in Studio; never retry after upload intent"}.get(phase,"reconcile prior checkpoint")
        f=tmp/"feedback_loop.jsonl"
        lines=history+[{"timestamp":utc(),"phase":phase,"root_cause":code,"evidence":key,"parameters":{"mix_crossfade_seconds":FADE},"adjustment":adj}]
        f.write_text("".join(json.dumps(x)+"\n" for x in lines))
        store.create(key,"feedback_loop.jsonl","text/plain",f)
        count=sum(x.get("phase")==phase for x in lines)
        checkpoint(phase,"blocked_for_review" if count>STATE_LIMIT or phase=="private_upload" else "failed",reason=code)
        return code
    try:
        for prev in history[-3:]:
            need(isinstance(prev,dict) and "adjustment" in prev,"invalid_feedback_log")
        counts={p:sum(r.get("phase")==p for r in history) for p in {r.get("phase") for r in history}}
        if any(n>STATE_LIMIT for n in counts.values()):
            return "blocked_for_review"
        mf=tmp/"manifest.json"
        store.download(env["PILOT_MANIFEST_DRIVE_ID"],store.src,mf,limit=32768)
        doc=approved_manifest(mf,key)
        checkpoint(phase)
        artifact=tmp/"private-pilot.mp4"; reportpath=tmp/"eval_report.json"
        if "eval_report.json" in existing and "private-pilot.mp4" in existing:
            phase="export"
            x=existing["private-pilot.mp4"]
            store.download(x["id"],store.dst,artifact,x["name"],280*1024*1024)
            report=store.read_json(existing["eval_report.json"],reportpath)
            need(report.get("decision")=="PASS" and report.get("artifact_sha256")==digest(artifact) and report.get("manifest_sha256")==key and report.get("policy_sha256")==policy,"saved_evaluation_digest_mismatch")
        else:
            phase="input_eval"
            inputs=[]
            for j,rec in enumerate([*doc["tracks"],doc["scene"]]):
                dest=tmp/f"{j}{Path(rec['name']).suffix.lower()}"
                store.download(rec["drive_id"],store.src,dest,rec["name"])
                inputs.append(dest)
            lengths=[inspect_track(inputs[j],rec) for j,rec in enumerate(doc["tracks"])]
            dims=inspect_scene(inputs[-1],doc["scene"])
            checkpoint("input_eval",dimensions=dims,tracks=3)
            phase="render"
            dur,joins=render(artifact,inputs[-1],inputs[:3],lengths)
            checkpoint("render",artifact_sha256=digest(artifact))
            phase="final_eval"
            report=final_report(artifact,dur,joins,key) | {"policy_sha256":policy}
            checkpoint("final_eval",artifact_sha256=report["artifact_sha256"])
            phase="export"
            need(artifact.stat().st_size<=280*1024*1024,"pilot_output_size")
            write(reportpath,report)
            store.create(key,"private-pilot.mp4","video/mp4",artifact)
            store.create(key,"eval_report.json","application/json",reportpath)
            checkpoint("export",artifact_sha256=report["artifact_sha256"])
        if action=="review":
            return "review_ready_in_private_drive"
        phase="private_upload"
        need(env.get("JSB_APPROVED_VIDEO_SHA256")==report["artifact_sha256"],"exact_private_upload_not_approved")
        intent=tmp/"upload_intent.json";write(intent,{"video_sha256":report["artifact_sha256"],"privacy":"private"})
        store.create(key,intent.name,"application/json",intent)
        x=youtube_private(artifact,report,doc,env)
        receipt=tmp/"upload_confirmed.json"
        write(receipt,{"video_id":x,"privacy":"private","video_sha256":report["artifact_sha256"],"manifest_sha256":key,"verified_at":utc()})
        store.create(key,receipt.name,"application/json",receipt)
        checkpoint(phase,artifact_sha256=report["artifact_sha256"])
        return "uploaded_private_verified"
    except Exception as exc:
        return persist_feedback(exc)

def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=("review","upload_private")); args=p.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="jsb-pilot-",dir=os.environ.get("RUNNER_TEMP")) as tmp:
            result=execute(os.environ,Path(tmp),args.action)
    except Exception as exc:
        result=exc.code if isinstance(exc,Blocked) else "blocked_runtime_or_state_unavailable"
    print(result)
    return 0 if result in {"review_ready_in_private_drive","uploaded_private_verified","already_uploaded_private"} else 1
if __name__=="__main__":sys.exit(main())
