#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,pathlib

def validate_maximum_score_gate(profile):
    rubric=profile.get("rubric") or {}; gate=rubric.get("maximum_score_gate")
    if not gate: return []
    failures=[]; declared=float(rubric.get("declared_total_points",-1))
    if gate.get("enabled") is not True: failures.append("MAXIMUM_SCORE_GATE_NOT_ENABLED")
    if gate.get("mode")!="MAXIMUM_ONLY": failures.append("MAXIMUM_SCORE_GATE_MODE_INVALID")
    if gate.get("target_level")!="EXCELENTE": failures.append("MAXIMUM_SCORE_TARGET_LEVEL_NOT_EXCELENTE")
    if abs(float(gate.get("target_points",-1))-declared)>1e-9: failures.append("MAXIMUM_SCORE_TARGET_POINTS_MISMATCH")
    if float(gate.get("target_percentage",-1))!=100.0: failures.append("MAXIMUM_SCORE_TARGET_NOT_100_PERCENT")
    for key in ("all_criteria_required","block_if_any_criterion_below_target","human_grade_confirmation_required","official_grade_is_not_model_claim"):
        if gate.get(key) is not True: failures.append("MAXIMUM_SCORE_GATE_REQUIRED_TRUE:"+key)
    ids=set()
    for row in rubric.get("criteria") or []:
        cid=str(row.get("id","")).strip()
        if not cid: failures.append("MAXIMUM_SCORE_CRITERION_ID_MISSING"); continue
        if cid in ids: failures.append("MAXIMUM_SCORE_CRITERION_ID_DUPLICATE:"+cid)
        ids.add(cid)
        if row.get("maximum_level")!="EXCELENTE": failures.append("CRITERION_MAXIMUM_LEVEL_NOT_EXCELENTE:"+cid)
        try:
            if abs(float(row.get("maximum_points",-1))-float(row.get("points",0)))>1e-9: failures.append("CRITERION_MAXIMUM_POINTS_MISMATCH:"+cid)
        except (TypeError,ValueError): failures.append("CRITERION_MAXIMUM_POINTS_INVALID:"+cid)
        if not str(row.get("maximum_level_descriptor","")).strip(): failures.append("CRITERION_MAXIMUM_DESCRIPTOR_MISSING:"+cid)
    return failures

def validate_rubric_coverage(profile,coverage):
    rubric=profile.get("rubric") or {}; gate=rubric.get("maximum_score_gate")
    if not gate: return {"status":"PASS","failures":[],"covered_criteria":0}
    expected={str(x.get("id")):x for x in rubric.get("criteria",[]) if x.get("id")}
    seen={}; failures=[]
    for row in coverage.get("criteria") or []:
        cid=str(row.get("criterion_id","")).strip()
        if not cid: failures.append("COVERAGE_CRITERION_ID_MISSING"); continue
        if cid in seen: failures.append("COVERAGE_CRITERION_DUPLICATE:"+cid)
        seen[cid]=row
        if cid not in expected: failures.append("COVERAGE_UNKNOWN_CRITERION:"+cid); continue
        criterion=expected[cid]
        if row.get("target_level")!="EXCELENTE": failures.append("COVERAGE_TARGET_LEVEL_NOT_EXCELENTE:"+cid)
        try:
            if abs(float(row.get("target_points",-1))-float(criterion.get("points",0)))>1e-9: failures.append("COVERAGE_TARGET_POINTS_MISMATCH:"+cid)
        except (TypeError,ValueError): failures.append("COVERAGE_TARGET_POINTS_INVALID:"+cid)
        refs=row.get("evidence_refs") or []
        if not isinstance(refs,list) or not any(str(x).strip() for x in refs): failures.append("COVERAGE_EVIDENCE_MISSING:"+cid)
    for cid in expected:
        if cid not in seen: failures.append("COVERAGE_CRITERION_MISSING:"+cid)
    if abs(float(coverage.get("target_points",-1))-float(rubric.get("declared_total_points",-2)))>1e-9: failures.append("COVERAGE_TOTAL_TARGET_MISMATCH")
    if coverage.get("target_level")!="EXCELENTE": failures.append("COVERAGE_GLOBAL_TARGET_NOT_EXCELENTE")
    return {"status":"PASS" if not failures else "FAIL","failures":failures,"covered_criteria":len(set(seen)&set(expected))}

def compile_rubric(profile):
    rubric=profile.get("rubric") or {}; criteria=rubric.get("criteria") or []
    gate_errors=validate_maximum_score_gate(profile)
    if gate_errors: raise ValueError("MAXIMUM_SCORE_GATE_INVALID:"+",".join(gate_errors))
    obligations=[]; total=0.0
    for row in criteria:
        cid=str(row.get("id","")).strip()
        if not cid: raise ValueError("RUBRIC_CRITERION_ID_MISSING")
        points=float(row.get("points",0)); total+=points; validation=str(row.get("validation","UNKNOWN"))
        item={"criterion_id":cid,"points":points,"requirement_text":row.get("text"),"validation_class":validation,
              "automated_assist":("AUTOMATED" in validation),"independent_or_human_required":("G23" in validation or "HUMAN" in validation),
              "claim_status":"UNKNOWN","evidence_ref":None}
        if rubric.get("maximum_score_gate"):
            item.update({"maximum_points":float(row["maximum_points"]),"target_level":"EXCELENTE",
                         "target_descriptor":row["maximum_level_descriptor"],"minimum_acceptable_points":float(row["maximum_points"]),
                         "score_claim_authority":"INSTRUCTOR_ONLY"})
        obligations.append(item)
    declared=float(rubric.get("declared_total_points",-1))
    if abs(total-declared)>1e-9: raise ValueError(f"RUBRIC_TOTAL_MISMATCH:{total}!={declared}")
    result={"schema":"DOCUMENT_FACTORY_RUBRIC_OBLIGATIONS/1.1","profile_id":profile.get("profile_id"),
            "profile_version":profile.get("profile_version"),"declared_total_points":declared,
            "criterion_count":len(obligations),"obligations":obligations,"certification_authority":False}
    if rubric.get("maximum_score_gate"):
        result["maximum_score_gate"]={"enabled":True,"mode":"MAXIMUM_ONLY","target_points":float(rubric["maximum_score_gate"]["target_points"]),
          "target_percentage":100.0,"target_level":"EXCELENTE","all_criteria_required":True,
          "block_if_any_criterion_below_target":True,"human_grade_confirmation_required":True,"official_grade_is_not_model_claim":True}
    return result

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("profile"); ap.add_argument("--out"); args=ap.parse_args()
    profile=json.loads(pathlib.Path(args.profile).read_text(encoding="utf-8")); result=compile_rubric(profile)
    text=json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n"
    if args.out: pathlib.Path(args.out).write_text(text,encoding="utf-8")
    else: print(text,end="")
if __name__=="__main__": main()
