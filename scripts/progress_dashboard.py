#!/usr/bin/env python3
"""Compute evidence-weighted Jazz Soul Beats progress without approving production."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path

VALID={"DONE","PARTIAL","BLOCKED","NOT VERIFIED"}

def _number(value, label: str) -> float:
    try:
        result=float(value)
    except (TypeError, ValueError):
        raise ValueError(f"invalid numeric weight: {label}")
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"weight must be finite and non-negative: {label}")
    return result

def calculate(payload: dict) -> dict:
    if not isinstance(payload, dict) or not isinstance(payload.get("areas"), list) or not payload["areas"]:
        raise ValueError("evidence must contain a non-empty areas list")
    areas=[]
    total=0.0
    area_weight_total=0.0
    blocking=[]
    all_done=True
    seen_areas=set()
    for area in payload["areas"]:
        if not isinstance(area, dict):
            raise ValueError("area must be an object")
        area_id=str(area.get("id","")).strip()
        if not area_id or area_id in seen_areas:
            raise ValueError("area ids must be non-empty and unique")
        seen_areas.add(area_id)
        weight=_number(area.get("weight"), f"area:{area_id}")
        area_weight_total += weight
        milestones=area.get("milestones")
        if not isinstance(milestones,list) or not milestones:
            raise ValueError(f"area {area_id} must contain milestones")
        score=0.0
        milestone_weight_total=0.0
        seen_milestones=set()
        for item in milestones:
            if not isinstance(item,dict):
                raise ValueError(f"area {area_id} milestone must be an object")
            milestone_id=str(item.get("id","")).strip()
            if not milestone_id or milestone_id in seen_milestones:
                raise ValueError(f"milestone ids must be non-empty and unique in area {area_id}")
            seen_milestones.add(milestone_id)
            status=item.get("status")
            evidence = item.get("evidence")
            if not isinstance(evidence, str) or not evidence.strip():
                raise ValueError(f"milestone evidence is required: {area_id}:{milestone_id}")
            if status not in VALID:
                raise ValueError(f"invalid status: {status}")
            milestone_weight=_number(item.get("weight"), f"milestone:{area_id}:{milestone_id}")
            milestone_weight_total += milestone_weight
            if status=="DONE":
                score+=milestone_weight
            elif status=="PARTIAL":
                score+=milestone_weight*0.5
                all_done=False
                blocking.append({"area":area_id,"milestone":milestone_id,"status":status,"evidence":evidence})
            else:
                all_done=False
                blocking.append({"area":area_id,"milestone":milestone_id,"status":status,"evidence":item.get("evidence","")})
        if not math.isclose(milestone_weight_total,1.0,rel_tol=0,abs_tol=1e-6):
            raise ValueError(f"milestone weights for area {area_id} must sum to 1.0")
        contribution=weight*score
        total+=contribution
        areas.append({"id":area_id,"label":area.get("label",""),"weight":weight,"score_percent":round(score*100,2),"weighted_contribution":round(contribution,2),"milestones":milestones})
    if not math.isclose(area_weight_total,100.0,rel_tol=0,abs_tol=1e-6):
        raise ValueError("area weights must sum to 100.0")
    verdict="READY" if all_done and not blocking else "NOT READY"
    return {"schema_version":1,"verdict":verdict,"weighted_progress_percent":round(total,2),"areas":areas,"blocking_milestones":blocking,"note":"READY requires a non-empty complete evidence set, valid weights, and every milestone explicitly DONE. CI success alone never yields production readiness."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    result=calculate(json.loads(args.input.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"verdict":result["verdict"],"weighted_progress_percent":result["weighted_progress_percent"],"blocking_count":len(result["blocking_milestones"])}))
if __name__=="__main__":
    main()
