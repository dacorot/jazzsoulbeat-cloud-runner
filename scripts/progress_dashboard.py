#!/usr/bin/env python3
"""Compute evidence-weighted Jazz Soul Beats progress without approving production."""
from __future__ import annotations
import argparse, json
from pathlib import Path
VALID={"DONE","PARTIAL","BLOCKED","NOT VERIFIED"}
def calculate(payload: dict) -> dict:
    areas=[]
    total=0.0
    blocking=[]
    for area in payload.get("areas",[]):
        weight=float(area["weight"])
        milestones=area.get("milestones",[])
        score=0.0
        for item in milestones:
            status=item["status"]
            if status not in VALID:
                raise ValueError(f"invalid status: {status}")
            if status=="DONE": score+=float(item["weight"])
            elif status=="PARTIAL": score+=float(item["weight"])*0.5
            if status in {"BLOCKED","NOT VERIFIED"}:
                blocking.append({"area":area["id"],"milestone":item["id"],"status":status,"evidence":item.get("evidence","")})
        score=min(1.0,score)
        contribution=weight*score
        total+=contribution
        areas.append({"id":area["id"],"label":area["label"],"weight":weight,"score_percent":round(score*100,2),"weighted_contribution":round(contribution,2),"milestones":milestones})
    verdict="NOT READY" if blocking else "READY"
    return {"schema_version":1,"verdict":verdict,"weighted_progress_percent":round(total,2),"areas":areas,"blocking_milestones":blocking,"note":"Progress is evidence-weighted; CI success alone never yields production readiness."}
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
