"""Tests create JSON / plain bytes only; never media, render, credentials or network."""
import copy
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from guardrails_check import asset,approved_manifest,Blocked,manifest,runtime,digest
from eval_gatekeeper import inspect_scene,inspect_track,final_report
from register_pilot_asset import register
from run_private_review_pilot import execute

def sample(n,image=False):
    s=f"{n:x}"*64
    core={"decision":"PASS","reviewer":"verified-reviewer","sha256":s}
    flags=("medium_shot","faces_legible","no_closeups","look_matches_channel","native_4k") if image else ("calm","instrumental","continuous","listening_complete")
    evidence=("visual","youtube_private_use") if image else ("composition","performance","master","synchronization","youtube_private_use")
    url="https://example.invalid/source"
    return {"id":f"asset-{n:02}","drive_id":f"diveid-{n:02}","name":f"asset-{n}."+("png" if image else "m4a"),
            "sha256":s,"title":f"Asset {n}","source_url":url,
            "license":{"name":"Example","url":url,"attribution":"Example attribution"},
            "rights":dict.fromkeys(evidence,url),
            "rights_review":{"decision":"VERIFIED","reviewer":"rights-reviewer","sha256":s},
            "editorial":core|dict.fromkeys(flags,True)}
def specimen():
    doc=json.loads((ROOT/"config/pilot_manifest.json").read_text())
    doc["tracks"]=[sample(i) for i in (1,2,3)]
    doc["scene"]=sample(4,True)
    return doc
def runtime_env():
    return {"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch","RUNNER_ENVIRONMENT":"github-hosted",
            "GITHUB_REPOSITORY":"dacorot/jazzsoulbeat-cloud-runner","JSB_FREE_PILOT_ENABLED":"true",
            "GITHUB_WORKFLOW_REF":"dacorot/jazzsoulbeat-cloud-runner/.github/workflows/private-review-pilot.yml@refs/heads/review",
            "JSB_APPROVED_MANIFEST_SHA256":"a"*64,"PILOT_MANIFEST_SHA256":"a"*64}

class PilotContract(unittest.TestCase):
    def test_exact_shape(self):
        doc=specimen()
        self.assertIs(manifest(doc),doc)
        doc["tracks"].pop()
        with self.assertRaisesRegex(Blocked,"three_tracks"):manifest(doc)
    def test_empty_public_template_does_not_run(self):
        with self.assertRaisesRegex(Blocked,"three_tracks"):manifest(json.loads((ROOT/"config/pilot_manifest.json").read_text()))
    def test_no_billing_or_public_or_unlisted(self):
        for key,val in [("privacy","public"),("privacy","unlisted"),("budget_usd",True),("budget_usd",1)]:
            with self.subTest(key=key,val=val),self.assertRaisesRegex(Blocked,"cost_privacy"):
                manifest(specimen()|{key:val})
    def test_audio_rights_individual(self):
        for key in ("composition","performance","master","synchronization","youtube_private_use"):
            d=specimen();del d["tracks"][0]["rights"][key]
            with self.subTest(key=key),self.assertRaisesRegex(Blocked,"individual_rights"):manifest(d)
    def test_closeup_unreadable_or_abnormal_blocks(self):
        for key in ("medium_shot","faces_legible","no_closeups","look_matches_channel","native_4k"):
            d=specimen();d["scene"]["editorial"][key]=False
            with self.subTest(key=key),self.assertRaisesRegex(Blocked,"editorial_evidence"):manifest(d)
    def test_duplicate_manifest_refs_are_rejected(self):
        for key in ("id","drive_id","name"):
            d=specimen();d["tracks"][1][key]=d["tracks"][0][key]
            with self.subTest(key=key),self.assertRaisesRegex(Blocked,"duplicate_asset"):manifest(d)
    def test_public_attribute_not_evidence(self):
        d=specimen();d["tracks"][0]["license"]["url"]="http://example.invalid"
        with self.assertRaisesRegex(Blocked,"license"):manifest(d)
    def test_private_share_links_not_allowed_in_evidence(self):
        d=specimen();d["tracks"][0]["source_url"]="https://example.invalid/?access_token=test"
        with self.assertRaisesRegex(Blocked,"source"):manifest(d)
    def test_exact_byte_manifest_gate(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"manifest.json";f.write_text(json.dumps(specimen()))
            expected=digest(f);self.assertEqual(approved_manifest(f,expected)["privacy"],"private")
            f.write_text(f.read_text()+"\n")
            with self.assertRaisesRegex(Blocked,"unapproved_manifest_digest"):approved_manifest(f,expected)
    def test_asset_review_not_transferred_to_new_bytes(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"source.m4a";f.write_bytes(b"ordinary test bytes; not media")
            d=sample(1);sha=digest(f)
            for key in ("rights_review","editorial"):d[key]["sha256"]=sha
            self.assertEqual(register(f,d)["sha256"],sha)
            f.write_bytes(b"new bytes")
            with self.assertRaisesRegex(Blocked,"rights_digest"):register(f,d)
    def test_pilot_admission_uses_file_hash_before_probe(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"data.txt";f.write_bytes(b"not media")
            with patch("eval_gatekeeper.probe") as probe:
                with self.assertRaisesRegex(Blocked,"track_digest"):inspect_track(f,sample(1))
                with self.assertRaisesRegex(Blocked,"scene_digest"):inspect_scene(f,sample(4,True))
                probe.assert_not_called()
    def test_noncloud_or_nonmanual_cannot_enter(self):
        runtime(runtime_env())
        for k in runtime_env():
            with self.subTest(k=k),self.assertRaises(Blocked):runtime(runtime_env()|{k:"bad"})
    def test_dual_approval_mismatch(self):
        with self.assertRaisesRegex(Blocked,"protected_manifest"):
            runtime(runtime_env()|{"JSB_APPROVED_MANIFEST_SHA256":"e"*64})
    def test_unknown_upload_is_never_retried(self):
        class Fake:
            def __init__(self,e):pass
            def list_receipts(self,key):return [{"name":"upload_intent.json"}]
        head=json.loads((ROOT/"config/private_agent_release.json").read_text())["sha"]
        with patch("run_private_review_pilot.run",return_value=(head,"")),patch("run_private_review_pilot.PrivateStore",Fake):
            with self.assertRaisesRegex(Blocked,"no_retry"):
                execute(runtime_env()|{"PILOT_AGENT_CHECKOUT":"unused"},Path("/tmp"),"upload_private")
    def test_confirmed_upload_is_idempotent(self):
        class Fake:
            def __init__(self,e):pass
            def list_receipts(self,key):return [{"name":"upload_intent.json"},{"name":"upload_confirmed.json"}]
        head=json.loads((ROOT/"config/private_agent_release.json").read_text())["sha"]
        with patch("run_private_review_pilot.run",return_value=(head,"")),patch("run_private_review_pilot.PrivateStore",Fake):
            self.assertEqual(execute(runtime_env()|{"PILOT_AGENT_CHECKOUT":"unused"},Path("/tmp"),"upload_private"),"already_uploaded_private")
    def test_default_triggers_and_archive(self):
        paths=list((ROOT/".github/workflows").glob("*.yml"))
        self.assertEqual({p.name for p in paths},{"private-review-pilot.yml","reusable-private-agent.yml"})
        self.assertEqual(len(list((ROOT/"docs/archive/root").glob("*.md"))),32)
        self.assertEqual(len(list((ROOT/"docs/archive/workflows").glob("*.yml"))),57)
        for f in paths:
            body=f.read_text()
            self.assertNotRegex(body,r"(?m)^  (schedule|push|workflow_run|pull_request_target):")
            self.assertNotIn("upload-artifact",body)
            self.assertNotIn("secrets: inherit",body)
    def test_secretless_media_free_preflight(self):
        body=(ROOT/".github/workflows/reusable-private-agent.yml").read_text()
        for phrase in ("DRIVE_TOKEN","YOUTUBE_TOKEN","ffmpeg","ffprobe","scan_full_library","self-test","run_private_review_pilot.py review"):
            self.assertNotIn(phrase,body)
        self.assertIn("unittest discover",body)
        self.assertIn("pull_request:\n    branches: [main]",body)
        self.assertNotIn("environment:",body)
    def test_workflow_only_protected_runtime(self):
        body=(ROOT/".github/workflows/private-review-pilot.yml").read_text()
        self.assertIn("environment: jsb-pilot-private",body)
        self.assertIn("needs: static_and_unit",body)
        self.assertNotIn("pull_request:",body)
        self.assertIn("ref: ${{ steps.verify.outputs.agent_sha }}",body)
        self.assertIn("timeout-minutes: 45",body)
        self.assertNotIn("id-token: write",body)
        self.assertNotIn("contents: write",body)
    def test_runtime_no_legacy_means_of_mutation(self):
        code=(ROOT/"scripts/run_private_review_pilot.py").read_text()+(ROOT/"scripts/pilot_private_store.py").read_text()
        for forbidden in (".delete(", ".update(", "publishAt", "drive-pull-library", "print(exc", "PRODUCTION_EVIDENCE_VERIFIER_INTEGRATED"):
            self.assertNotIn(forbidden,code)
        self.assertIn('"privacyStatus":"private"',code)
        self.assertIn('approval', (ROOT/"docs/PILOT_RUNBOOK.md").read_text().lower())
    def test_only_one_pinned_private_agent_sha(self):
        q=json.loads((ROOT/"config/private_agent_release.json").read_text())
        self.assertEqual(q["repository"],"dacorot/jazzsoulbeat-agent")
        self.assertRegex(q["sha"],r"^[a-f0-9]{40}$")
    def test_exactly_one_active_skill(self):
        self.assertEqual([p.parent.name for p in (ROOT/".codex/skills").glob("*/SKILL.md")],["jazz-soul-beat"])

if __name__=="__main__":unittest.main()
