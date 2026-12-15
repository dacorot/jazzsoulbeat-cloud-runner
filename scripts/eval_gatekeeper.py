"""Metadata checks plus measured full-stream decode and gap checks; editorial receipt required."""
import json,re,subprocess
from guardrails_check import need,digest,Blocked

def run(args,timeout=900):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
        need(p.returncode==0,"media_tool_failed")
        return p.stdout,p.stderr
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise Blocked("media_tool_failed") from exc

def probe(path):
    return json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],30)[0])

def inspect_track(path, rec):
    need(digest(path)==rec["sha256"],"track_digest_mismatch")
    info=probe(path)
    need(len(info["streams"])==1 and info["streams"][0]["codec_type"]=="audio","track_not_audio_only")
    seconds=float(info["format"]["duration"])
    need(170<=seconds<=420,"pilot_track_duration")
    return seconds

def inspect_scene(path,rec):
    need(digest(path)==rec["sha256"],"scene_digest_mismatch")
    streams=probe(path)["streams"]
    need(len(streams)==1 and streams[0]["codec_type"]=="video","scene_not_single_image")
    v=streams[0]
    need(v["codec_name"] in ("png","mjpeg") and 1920<=v["width"]<=4096 and 1080<=v["height"]<=2304 and v["width"]*9==v["height"]*16,"scene_dimensions_or_format")
    # A signed-off reference hash is needed; dimensions do not prove faces or the channel look.
    return [v["width"],v["height"]]

def final_report(path, expected, joins, source_digest):
    meta=probe(path)
    v=[s for s in meta["streams"] if s["codec_type"]=="video"]
    a=[s for s in meta["streams"] if s["codec_type"]=="audio"]
    need(len(v)==len(a)==1 and len(meta["streams"])==2 and v[0]["codec_name"]=="h264" and a[0]["codec_name"]=="aac","output_streams")
    length=float(meta["format"]["duration"])
    need(abs(length-expected)<.25 and 500<=length<=1260,"pilot_output_duration")
    run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),"-map","0","-f","null","-"])
    cmd=["ffmpeg","-nostdin","-hide_banner","-i",str(path),"-vn","-af","silencedetect=n=-45dB:d=0.7,ebur128=peak=true","-f","null","-"]
    log=run(cmd)[1]
    need(not re.search(r"silence_start:",log),"excessive_silence")
    lv=re.findall(r"\bI:\s*(-?[0-9]+(?:\.[0-9]+)?)\s+LUFS",log)
    pv=re.findall(r"Peak:\s*(-?[0-9]+(?:\.[0-9]+)?)\s+dBFS",log)
    need(lv and pv and -20<=float(lv[-1])<=-12 and float(pv[-1])<=-1,"loudness_or_true_peak")
    evalu=[]
    for t in joins:
        rms=[]
        for start in (t-2.0,t+1.5):
            log=run(["ffmpeg","-nostdin","-hide_banner","-ss",f"{start:.3f}","-i",str(path),"-t","1","-vn","-af","volumedetect","-f","null","-"],30)[1]
            m=re.search(r"mean_volume:\s*(-?[0-9.]+) dB", log)
            need(m is not None,"join_measurement_missing")
            rms.append(float(m.group(1)))
        delta=abs(rms[0]-rms[1]);need(delta<=5,"join_level_jump");evalu.append(round(delta,2))
    return {"decision":"PASS","scope":"private-review-pilot","artifact_sha256":digest(path),"manifest_sha256":source_digest,"duration_seconds":length,"joins_db":evalu,"lufs":float(lv[-1]),"true_peak_dbtp":float(pv[-1]),"full_decoded":True}
