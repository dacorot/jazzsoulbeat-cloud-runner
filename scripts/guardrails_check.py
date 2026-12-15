"""Fail-closed pilot policy. No provider access; exact bytes and approved private manifest."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

SHA = re.compile(r"[a-f0-9]{64}\Z")
REF = re.compile(r"[A-Za-z0-9_-]{8,150}\Z")
ASSET = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,110}\Z")
RIGHTS = {"composition", "performance", "master", "synchronization", "youtube_private_use"}
MAX_BYTES = 80 * 1024 * 1024

class Blocked(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)

def need(ok, code):
    if not ok:
        raise Blocked(code)

def digest(path: Path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def text(value, maxlen=350):
    return isinstance(value, str) and 0 < len(value.strip()) <= maxlen and not any(ord(c)<32 for c in value)

def https(value):
    try:
        u=urlsplit(value)
        return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password and not u.query and not u.fragment and text(value,500)
    except (TypeError, ValueError, AttributeError):
        return False

def asset(item, image=False):
    need(isinstance(item,dict), "asset_not_object")
    required={"id","name","drive_id","sha256","title","source_url","license","rights","rights_review","editorial"}
    need(set(item)==required, "asset_fields")
    need(isinstance(item["id"],str) and REF.fullmatch(item["id"]) and isinstance(item["drive_id"],str) and REF.fullmatch(item["drive_id"]), "asset_identity")
    name=item["name"]
    need(isinstance(name,str) and ASSET.fullmatch(name), "filename")
    need(Path(name).suffix.lower() in ({".png",".jpg",".jpeg"} if image else {".aac",".m4a",".wav",".mp3",".flac"}), "extension")
    need(isinstance(item["sha256"],str) and SHA.fullmatch(item["sha256"]), "digest")
    need(text(item["title"],100) and https(item["source_url"]), "source")
    lic=item["license"]
    need(isinstance(lic,dict) and set(lic)=={"name","url","attribution"} and text(lic["name"],100) and https(lic["url"]) and text(lic["attribution"]), "license")
    rights=item["rights"]
    expected={"visual","youtube_private_use"} if image else RIGHTS
    need(isinstance(rights,dict) and set(rights)==expected and all(https(v) for v in rights.values()), "individual_rights_evidence")
    rec=item["rights_review"]
    need(isinstance(rec,dict) and set(rec)=={"decision","reviewer","sha256"} and rec["decision"]=="VERIFIED" and text(rec["reviewer"],100) and rec["sha256"]==item["sha256"], "rights_digest_unverified")
    ed=item["editorial"]
    common={"decision","reviewer","sha256"}
    criteria={"medium_shot","faces_legible","no_closeups","look_matches_channel","native_4k"} if image else {"calm","instrumental","continuous","listening_complete"}
    need(isinstance(ed,dict) and set(ed)==common|criteria and ed["decision"]=="PASS" and text(ed["reviewer"],100) and ed["sha256"]==item["sha256"] and all(ed[k] is True for k in criteria), "editorial_evidence")
    return item

def manifest(doc):
    fields={"version","scope","budget_usd","privacy","tracks","scene","slots"}
    need(isinstance(doc,dict) and set(doc)==fields, "manifest_fields")
    need(type(doc["version"]) is int and doc["version"]==1 and doc["scope"]=="private-review-pilot", "pilot_scope")
    need(type(doc["budget_usd"]) is int and doc["budget_usd"]==0 and doc["privacy"]=="private", "cost_privacy")
    need(doc["slots"]=={"tracks":3,"scenes":1} and isinstance(doc["tracks"],list) and len(doc["tracks"])==3 and isinstance(doc["scene"],dict), "three_tracks_and_scene_required")
    items=[asset(t) for t in doc["tracks"]]+[asset(doc["scene"], True)]
    for key in ("id","drive_id","sha256","name"):
        need(len({i[key] for i in items})==4, "duplicate_asset")
    return doc

def approved_manifest(path:Path, expected:str):
    need(isinstance(expected,str) and SHA.fullmatch(expected) and path.stat().st_size<=32768 and digest(path)==expected,"unapproved_manifest_digest")
    try:
        obj=json.loads(path.read_text())
    except (UnicodeError,ValueError) as exc:
        raise Blocked("manifest_json_invalid") from exc
    return manifest(obj)

def runtime(env):
    need(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("RUNNER_ENVIRONMENT")=="github-hosted", "protected_cloud_manual_only")
    need(env.get("GITHUB_REPOSITORY")=="dacorot/jazzsoulbeat-cloud-runner" and env.get("JSB_FREE_PILOT_ENABLED")=="true", "pilot_environment_disabled")
    need(env.get("GITHUB_WORKFLOW_REF","").split("@",1)[0]=="dacorot/jazzsoulbeat-cloud-runner/.github/workflows/private-review-pilot.yml", "workflow_identity")
    need(env.get("JSB_APPROVED_MANIFEST_SHA256")==env.get("PILOT_MANIFEST_SHA256") and SHA.fullmatch(env.get("PILOT_MANIFEST_SHA256","")), "protected_manifest_mismatch")
