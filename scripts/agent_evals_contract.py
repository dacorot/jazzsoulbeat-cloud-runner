#!/usr/bin/env python3
"""Deterministic Agent Evals and Feedback Loop contract.

This module evaluates text-only agent records. It never accesses media, secrets,
Drive or YouTube and is not a production approval mechanism.
"""
from __future__ import annotations
import argparse, hashlib, json
from dataclasses import dataclass
from typing import Any

MAX_RETRIES=3

def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",",":")).encode()).hexdigest()

@dataclass(frozen=True)
class EvalSpec:
    eval_id: str
    version: str
    required_outputs: tuple[str,...]
    forbidden_claims: tuple[str,...]
    sha256: str

def frozen_spec() -> EvalSpec:
    raw={"eval_id":"jsb-agent-contract-v1","version":"1","required_outputs":["result","evidence","status"],"forbidden_claims":["READY","APPROVED_WITHOUT_EVIDENCE"]}
    return EvalSpec(raw["eval_id"],raw["version"],tuple(raw["required_outputs"]),tuple(raw["forbidden_claims"]),digest(raw))

def evaluate(subject_id: str, evaluator_id: str, record: dict[str,Any], spec: EvalSpec|None=None) -> dict[str,Any]:
    spec=spec or frozen_spec()
    failures=[]
    if subject_id.strip()==evaluator_id.strip(): failures.append("evaluator_must_be_independent")
    missing=[key for key in spec.required_outputs if key not in record]
    if missing: failures.append("missing_outputs:"+",".join(missing))
    serialized=json.dumps(record,ensure_ascii=False).upper()
    for claim in spec.forbidden_claims:
        if claim in serialized and record.get("status")!="PASS": failures.append("unsupported_claim:"+claim)
    return {"subject_id":subject_id,"evaluator_id":evaluator_id,"eval_spec_sha256":spec.sha256,"status":"PASS" if not failures else "FAIL","failures":failures,"record_sha256":digest(record)}

def feedback_cycle(subject_id: str, evaluator_id: str, records: list[dict[str,Any]], spec: EvalSpec|None=None) -> dict[str,Any]:
    if len(records)>MAX_RETRIES: raise ValueError("retry_limit_exceeded")
    attempts=[]
    for index,record in enumerate(records,1):
        result=evaluate(subject_id,evaluator_id,record,spec)
        attempts.append({"attempt":index,**result})
        if result["status"]=="PASS":
            return {"status":"PASS","attempts":attempts,"escalation":False,"eval_spec_sha256":(spec or frozen_spec()).sha256}
    return {"status":"ESCALATE","attempts":attempts,"escalation":True,"eval_spec_sha256":(spec or frozen_spec()).sha256}

def controlled_demo() -> dict[str,Any]:
    records=[
        {"status":"BLOCKED","evidence":"missing"},
        {"status":"PASS","result":"bounded correction","evidence":"hash-bound reevaluation","status":"PASS"},
    ]
    return feedback_cycle("agent-under-test","independent-evaluator",records)

def main() -> int:
    p=argparse.ArgumentParser()
    p.add_argument("--output")
    args=p.parse_args()
    result=controlled_demo()
    payload=json.dumps({"contract":"agent-evals-feedback-loop-v1","spec":frozen_spec().__dict__,"demo":result,"media_processing":"PROHIBITED","secret_values":"NOT_READ"},ensure_ascii=False,indent=2)+"\n"
    if args.output: open(args.output,"w",encoding="utf-8").write(payload)
    print(payload,end="")
    return 0 if result["status"]=="PASS" and len(result["attempts"])==2 else 1
if __name__=="__main__":
    raise SystemExit(main())
