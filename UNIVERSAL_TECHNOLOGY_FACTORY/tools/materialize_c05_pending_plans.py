"""Persist mandatory source-bound C05 implementation work orders using UF M01/M02 and M03.

Every source case in the pending partition is an obligation, not an optional candidate. This
records the work order without falsely promoting it to an executable plan, execution, or certification.
"""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

UF_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(UF_ROOT))
from runtime.engine_execution import execute_engine

MISSION="UF-PROJ-9026"
AUTH={"approved":True,"mission_id":MISSION,"engine_ids":["M01","M02","M03"],"authorization_id":"UF-C05-MANDATORY-WORK-ORDER-20261201"}
TRAINING={"dimension":16,"window":2,"epochs":2,"min_count":1,"negative_samples":1,"learning_rate":0.025,"seed":42}
THRESHOLDS={"min_similarity":0.1,"min_margin":0.03}

def sha(data): return hashlib.sha256(data).hexdigest()
def canonical(value): return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def get_id(row):
    for key in ("CASE_ID","case_id","id"):
        value=row.get(key)
        if isinstance(value,str) and re.fullmatch(r"MGL5-INF-\d{4}",value): return value
    for key in ("source","case","plan"):
        if isinstance(row.get(key),dict):
            value=get_id(row[key])
            if value:return value
    return None
def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
def partition_source_population(backlog,coverage):
    source_ids=[get_id(x) for x in backlog]; coverage_ids=[get_id(x) for x in coverage]
    if None in source_ids+coverage_ids: raise ValueError("Invalid case ID in source backlog or coverage matrix")
    if len(source_ids)!=1000 or len(set(source_ids))!=1000: raise ValueError("Source backlog is not exactly 1,000 unique cases")
    if len(coverage_ids)!=1000 or len(set(coverage_ids))!=1000: raise ValueError("Coverage matrix is not exactly 1,000 unique cases")
    if set(source_ids)!=set(coverage_ids): raise ValueError("Source backlog and coverage matrix do not describe the same case population")
    coverage_by_id={get_id(x):x for x in coverage}
    compiled_ids=[ident for ident,row in coverage_by_id.items() if row.get("ready_for_execution") is True]
    pending_ids=[ident for ident,row in coverage_by_id.items() if row.get("ready_for_execution") is not True]
    if set(compiled_ids)&set(pending_ids) or set(source_ids)!=(set(compiled_ids)|set(pending_ids)): raise ValueError("Coverage matrix does not partition source cases")
    by_id={get_id(x):x for x in backlog}
    return by_id,compiled_ids,pending_ids
def find_file(root,name):
    matches=list(Path(root).rglob(name))
    if len(matches)!=1: raise ValueError(f"Expected one {name}; found {len(matches)}")
    return matches[0]
def _field(lines,*labels):
    for line in lines:
        for label in labels:
            if line.upper().startswith((label+":").upper()):
                return line.split(":",1)[1].strip() or None
    return None
def extract_source_fields(excerpt,ident):
    lines=[x.strip() for x in excerpt.splitlines() if x.strip()]
    title=ident
    for line in lines[:4]:
        m=re.search(r"^(?:###?\s*)?\["+re.escape(ident)+r"\]\s*(?:[—-]\s*)?(.+)$",line)
        if m:title=m.group(1).strip();break
        m=re.search(re.escape(ident)+r"\s*[—-]\s*(.+)$",line)
        if m:title=m.group(1).strip();break
    out={
      "title":title,"domain":_field(lines,"DOMINIO","DOMAIN"),
      "operation":_field(lines,"FUENTE/OPERACIÓN","FUENTE/OPERACION","SOURCE/OPERATION","OPERACIÓN","OPERACION"),
      "fixture_instruction":_field(lines,"FIXTURE+EJECUCIÓN","FIXTURE+EJECUCION","FIXTURE/EXECUTION","FIXTURE"),
      "pass_criterion":_field(lines,"PASS","PASS CRITERION","CRITERIO PASS"),
      "oracle_requirement":_field(lines,"ORÁCULO","ORACULO","ORACLE"),
      "negative_requirement":_field(lines,"NEGATIVE","NEGATIVE CONTROL","CONTROL NEGATIVO"),
      "boundary_requirement":_field(lines,"BOUNDARY","BOUNDARY CONTROL","CONTROL DE FRONTERA"),
    }
    if not out["domain"]:
        domain=re.search(r"\bD\d{2}\b[^\n]*",title)
        if domain: out["domain"]=domain.group(0).strip()
    out["missing_fields"]=[k for k in ("domain","operation","fixture_instruction","pass_criterion","oracle_requirement") if not out[k]]
    return out

def build_m02_payload(ident,fields,classification):
    classified=bool(classification and classification.get("classification_status")=="CLASSIFIED" and classification.get("planning_objective") and classification.get("planning_deliverable"))
    operation=fields.get("operation") or fields.get("title") or ident
    objective=classification["planning_objective"] if classified else f"Source-derived objective for {ident}: {operation}"
    deliverable=classification["planning_deliverable"] if classified else f"Source-derived deliverable for {ident}: {fields.get('title') or ident}"
    return {
      "operation":"BUILD_PLAN","objective":objective,
      "constraints":[
        "Exact C05 source excerpt and hashes are normative; preserve identifiers and acceptance wording.",
        "This record is a mandatory C05 implementation obligation, not an optional proposal; it does not falsely claim an executable plan, C05 execution, or certification.",
        "Do not invent fixture literals, negative-control values, boundary thresholds, or external approvals.",
        "Do not compile before a specialized C05 executor, both controls, and an independent oracle are registered."
      ],
      "deliverables":[deliverable,"Typed deterministic fixture derived from the source fixture instruction.","Case-specific negative control derived from source constraints.","Case-specific boundary control derived from source limits.","Independent oracle and source-linked evidence manifest."],
      "acceptance_criteria":[
        f"Source PASS criterion: {fields.get('pass_criterion') or 'NOT_EXTRACTED; recover before compilation.'}",
        f"Source oracle requirement: {fields.get('oracle_requirement') or 'NOT_EXTRACTED; recover before compilation.'}",
        "Three independent NORMAL executions from clean state with distinct RUN_IDs.",
        "Source-specific NEGATIVE and BOUNDARY controls must both execute.",
        "An independent oracle must validate semantics, provenance, and artifact hashes."
      ],
      "verification_methods":["C05 compiler, three NORMAL runs, NEGATIVE and BOUNDARY controls, independent oracle, and SHA-256 readback."],
      "dependencies":["Specialized C05 executor","Negative-control implementation","Boundary-control implementation","Independent validator and provenance ledger"],
      "risks":["M01 classification may be ambiguous or out of vocabulary; source remains authoritative.","Source may omit fixture literals or boundary parameters; recover them before compilation.","Some operations may require a legitimate external actor or authority."],
      "milestones":["M01 interpretation","M02 mandatory implementation work order","M03 dependency preflight","Specialized executor","Negative and boundary controls","C05 compilation and execution","Independent validation"]
    }
def m03_preflight(model_b64,model_sha):
    components=[
      {"id":"classify-request","depends_on":[],"engine_id":"M01","provides":{"classified-planning-objective":"1","classified-planning-deliverable":"1","semantic-classification":"1"},
       "payload":{"operation":"CLASSIFY_TEXT","encoder_artifact_base64":model_b64,"encoder_artifact_sha256":model_sha,"request_text":"C05 dependency preflight","decision_thresholds":THRESHOLDS}},
      {"id":"build-plan","depends_on":["classify-request"],"engine_id":"M02","requires":{"classified-planning-objective":"1","classified-planning-deliverable":"1"},
       "payload":{"objective":None,"constraints":["Preserve source criteria."],"deliverables":[None],"acceptance_criteria":["Source PASS criterion is satisfied."],"verification_methods":["C05 independent validation."],"dependencies":["Specialized C05 executor"],"risks":["Fixture may be incomplete."],"milestones":["Interpret","Plan","Validate"]},
       "input_bindings":[{"from_component":"classify-request","source_path":"/result/planning_objective","target_path":"/objective"},{"from_component":"classify-request","source_path":"/result/planning_deliverable","target_path":"/deliverables/0"}]}
    ]
    receipt=execute_engine("M03",MISSION,{"operation":"RESOLVE_DEPENDENCIES","components":components},AUTH)
    result=receipt["result"]
    if result.get("resolution_status")!="RESOLVED" or result.get("capability_status")!="SATISFIED": raise RuntimeError(f"M03 dependency preflight failed: {result}")
    return {"resolution_status":result["resolution_status"],"capability_status":result["capability_status"],"execution_performed":False,"receipt_sha256":receipt["receipt_sha256"],"runtime_capability_checks":result.get("runtime_capability_checks",[])}

def main():
    ap=argparse.ArgumentParser()
    for name in ("artifact-root","source","output","summary","source-run-id","source-head-sha","source-branch"): ap.add_argument("--"+name,required=True)
    ap.add_argument("--source-run-conclusion",default="unknown")
    ap.add_argument("--artifact-id",default=None)
    ap.add_argument("--artifact-name",default=None)
    ap.add_argument("--backlog-artifact-id",default=None)
    ap.add_argument("--coverage-artifact-id",default=None)
    ap.add_argument("--backlog-artifact-name",default=None)
    ap.add_argument("--coverage-artifact-name",default=None)
    ap.add_argument("--training-corpus",default=str(UF_ROOT/"runtime"/"m01_training_corpus.json"))
    args=ap.parse_args()
    root=Path(args.artifact_root); source=Path(args.source); output=Path(args.output); summary_path=Path(args.summary)
    source_hash=sha(source.read_bytes())
    backlog_path=find_file(root,"C05_SOURCE_PLAN_BACKLOG.jsonl")
    coverage_path=find_file(root,"C05_COVERAGE_MATRIX.jsonl")
    backlog=read_jsonl(backlog_path); coverage=read_jsonl(coverage_path)
    by_id,compiled_ids,pending_ids=partition_source_population(backlog,coverage)
    rows=[by_id[x] for x in sorted(pending_ids)]

    # Idempotent recovery: verify an existing append-only output; never overwrite it.
    if output.exists() or summary_path.exists():
        if not output.is_file() or not summary_path.is_file():
            raise FileExistsError("Append-only recovery requires both candidate JSONL and summary")
        existing_summary=json.loads(summary_path.read_text(encoding="utf-8"))
        existing_rows=read_jsonl(output)
        existing_ids=[get_id(item) for item in existing_rows]
        if len(existing_rows)!=len(pending_ids) or None in existing_ids or len(set(existing_ids))!=len(existing_ids) or set(existing_ids)!=set(pending_ids):
            raise ValueError("APPEND_ONLY_EXISTING_CANDIDATES_POPULATION_MISMATCH")
        if sha(output.read_bytes())!=existing_summary.get("candidate_jsonl_sha256"):
            raise ValueError("APPEND_ONLY_EXISTING_CANDIDATE_SHA256_MISMATCH")
        expected_summary={
            "source_c05_run_id":args.source_run_id,
            "source_c05_run_conclusion":args.source_run_conclusion,
            "source_c05_head_sha":args.source_head_sha,
            "source_c05_branch":args.source_branch,
            "source_c05_backlog_artifact_id":args.backlog_artifact_id,
            "source_c05_coverage_artifact_id":args.coverage_artifact_id,
            "source_c05_backlog_artifact_name":args.backlog_artifact_name,
            "source_c05_coverage_artifact_name":args.coverage_artifact_name,
            "source_file_sha256":source_hash,
            "source_case_count":len(backlog),
            "coverage_ready_count":len(compiled_ids),
            "pending_source_case_count":len(pending_ids),
            "candidate_count":len(pending_ids),
            "certification_status":"NOT_CERTIFIED",
            "terminal_state":"MANDATORY_WORK_ORDERS_PERSISTED_PENDING_EXECUTABLE_PLANS_CONTROLS_AND_C05_COMPILATION"
        }
        mismatches=[key for key,value in expected_summary.items() if existing_summary.get(key)!=value]
        if mismatches: raise ValueError("APPEND_ONLY_EXISTING_SUMMARY_MISMATCH:"+",".join(mismatches))
        row_counts=Counter(); row_families=Counter()
        for item in existing_rows:
            declared=item.get("candidate_sha256")
            payload=dict(item); payload.pop("candidate_sha256",None)
            if not isinstance(declared,str) or sha(canonical(payload).encode("utf-8"))!=declared:
                raise ValueError("APPEND_ONLY_EXISTING_CANDIDATE_RECORD_HASH_MISMATCH:"+str(get_id(item)))
            if item.get("execution_authorized") is not False or item.get("certification_status")!="NOT_CERTIFIED" or item.get("c05_compilation_status")!="NOT_COMPILED" or item.get("c05_execution_status")!="NOT_RUN":
                raise ValueError("APPEND_ONLY_EXISTING_CANDIDATE_PROMOTION_VIOLATION:"+str(get_id(item)))
            if (item.get("source") or {}).get("file_sha256")!=source_hash:
                raise ValueError("APPEND_ONLY_EXISTING_CANDIDATE_SOURCE_HASH_MISMATCH:"+str(get_id(item)))
            if item.get("negative_control",{}).get("status")!="PENDING_SPECIALIZED_C05_ADAPTER" or item.get("boundary_control",{}).get("status")!="PENDING_SPECIALIZED_C05_ADAPTER":
                raise ValueError("APPEND_ONLY_EXISTING_CONTROL_STATE_MISMATCH:"+str(get_id(item)))
            row_counts[item.get("status","MISSING_STATUS")]+=1
            row_counts["M01_"+str((item.get("m01") or {}).get("classification_status") or "MISSING_STATUS")]+=1
            row_families[((item.get("m01") or {}).get("family") or {}).get("selected_category") or "UNCLASSIFIED"]+=1
        if dict(row_counts)!=existing_summary.get("counts") or dict(row_families)!=existing_summary.get("by_m01_family"):
            raise ValueError("APPEND_ONLY_EXISTING_AGGREGATE_MISMATCH")
        print(json.dumps({"candidate_count":len(existing_rows),"candidate_jsonl_sha256":existing_summary["candidate_jsonl_sha256"],"existing_output_verified":True,"certification_status":"NOT_CERTIFIED"},sort_keys=True))
        return 0
    for row in rows:
        meta=row.get("source_metadata") or row.get("source") or {}; excerpt=row.get("source_excerpt") or meta.get("excerpt")
        declared_source_hash=str(meta.get("file_sha256") or meta.get("source_sha256") or "").removeprefix("sha256:")
        if declared_source_hash!=source_hash: raise ValueError(f"{get_id(row)} source file hash mismatch")
        if not isinstance(excerpt,str) or not excerpt.strip(): raise ValueError(f"{get_id(row)} source excerpt missing")
        expected=str(meta.get("excerpt_sha256","")).removeprefix("sha256:")
        if expected and sha(excerpt.encode("utf-8"))!=expected: raise ValueError(f"{get_id(row)} excerpt hash mismatch")

    corpus=json.loads(Path(args.training_corpus).read_text(encoding="utf-8"))
    if not isinstance(corpus,list) or not 40<=len(corpus)<=256: raise ValueError("M01 corpus must contain 40..256 labeled records")
    training=execute_engine("M01",MISSION,{"operation":"TRAIN_DISTRIBUTIONAL_ENCODER","corpus":corpus,"training":{"dimension":16,"window":2,"epochs":2,"min_count":1,"negative_samples":1,"learning_rate":0.025,"seed":42}},AUTH)
    trained=training["result"]; model_b64=trained.get("model_artifact_base64"); model_sha=trained.get("model_artifact_sha256")
    if not isinstance(model_b64,str) or not model_b64 or not isinstance(model_sha,str) or len(model_sha)!=64: raise RuntimeError("M01 did not produce a valid local encoder artifact")
    graph=m03_preflight(model_b64,model_sha)
    counts=Counter(); domains=Counter(); families=Counter()
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("x",encoding="utf-8",newline="\n") as handle:
        for row in rows:
            ident=get_id(row); meta=row.get("source_metadata") or row.get("source") or {}; excerpt=row.get("source_excerpt") or meta.get("excerpt"); fields=extract_source_fields(excerpt,ident)
            request="\n".join(v for v in (fields["title"],fields["domain"],fields["operation"],fields["fixture_instruction"],fields["pass_criterion"],fields["oracle_requirement"]) if v) or excerpt
            candidate={"schema_version":"1.0","mission_id":MISSION,"case_id":ident,"obligation_class":"MANDATORY_C05_SOURCE_TRAINING_CASE","obligation_status":"OPEN_IMPLEMENTATION_REQUIRED","source_population_unique_verified":True,
              "source":{"file":meta.get("source_file") or meta.get("file"),"file_sha256":source_hash,"excerpt_sha256":meta.get("excerpt_sha256"),"line_start":meta.get("line_start"),"line_end":meta.get("line_end"),"source_blob":meta.get("source_blob")},
              "source_fields":fields,"m03_dependency_preflight":graph,"m01":{},"m02_plan":None,
              "negative_control":{"status":"PENDING_SPECIALIZED_C05_ADAPTER","source_requirement":fields["negative_requirement"]},
              "boundary_control":{"status":"PENDING_SPECIALIZED_C05_ADAPTER","source_requirement":fields["boundary_requirement"]},
              "c05_compilation_status":"NOT_COMPILED","c05_execution_status":"NOT_RUN","execution_authorized":False,"certification_status":"NOT_CERTIFIED"}
            try:
                m01=execute_engine("M01",MISSION,{"operation":"CLASSIFY_TEXT","encoder_artifact_base64":model_b64,"encoder_artifact_sha256":model_sha,"request_text":request[:16000],"decision_thresholds":{"min_similarity":0.1,"min_margin":0.03}},AUTH)
                classification=m01["result"]; status=classification.get("classification_status","MISSING_STATUS")
                intent=classification.get("intent") or {}; family=classification.get("family") or {}
                candidate["m01"]={"classification_status":status,"intent":intent,"family":family,"planning_objective":classification.get("planning_objective"),"planning_deliverable":classification.get("planning_deliverable"),"known_token_count":classification.get("known_token_count"),"out_of_vocabulary_ratio":classification.get("out_of_vocabulary_ratio"),"encoder_artifact_sha256":classification.get("encoder_artifact_sha256"),"receipt_sha256":m01["receipt_sha256"]}
                domains[fields.get("domain") or "UNPARSED"]+=1; families[family.get("selected_category") or "UNCLASSIFIED"]+=1; counts["M01_"+status]+=1
                m02=execute_engine("M02",MISSION,build_m02_payload(ident,fields,classification),AUTH); plan=m02["result"]
                if plan.get("execution_authorized") is not False: raise RuntimeError("M02 work order unexpectedly authorized product execution")
                plan_sha=plan.get("plan_sha256")
                if not isinstance(plan_sha,str) or len(plan_sha)!=64: raise RuntimeError("M02 did not return a valid plan SHA-256")
                candidate["m02_plan"]={"plan_sha256":plan_sha,"receipt_sha256":m02["receipt_sha256"],"plan_status":plan.get("plan_status"),"plan_completeness":plan.get("plan_completeness"),"execution_authorized":False,"plan":plan}
                if fields["missing_fields"]: candidate["status"]="MANDATORY_IMPLEMENTATION_REQUIRED_SOURCE_FIELD_RECOVERY"
                elif status=="CLASSIFIED": candidate["status"]="MANDATORY_IMPLEMENTATION_REQUIRED_SPECIALIZED_EXECUTOR_AND_CONTROLS"
                else: candidate["status"]="MANDATORY_IMPLEMENTATION_REQUIRED_M01_ROUTING_REVIEW_AND_SPECIALIZED_EXECUTOR"
            except Exception as exc:
                candidate["status"]="MANDATORY_WORK_ORDER_GENERATION_FAILED"; candidate["error"]={"type":type(exc).__name__,"message":str(exc)[:1000]}
            counts[candidate["status"]]+=1
            candidate["candidate_sha256"]=hashlib.sha256(canonical(candidate).encode("utf-8")).hexdigest()
            handle.write(canonical(candidate)+"\n")
    output_sha=sha(output.read_bytes())
    summary={"schema_version":"1.0","mission_id":MISSION,"generated_at_utc":datetime.now(timezone.utc).isoformat(),
      "source_c05_run_id":args.source_run_id,"source_c05_run_conclusion":args.source_run_conclusion,"source_c05_head_sha":args.source_head_sha,"source_c05_branch":args.source_branch,
      "source_c05_artifact_id":args.artifact_id,"source_c05_artifact_name":args.artifact_name,
      "source_c05_backlog_artifact_id":args.backlog_artifact_id,"source_c05_coverage_artifact_id":args.coverage_artifact_id,
      "source_c05_backlog_artifact_name":args.backlog_artifact_name,"source_c05_coverage_artifact_name":args.coverage_artifact_name,
      "source_file_sha256":source_hash,"source_case_count":len(backlog),"coverage_ready_count":len(compiled_ids),"pending_source_case_count":len(rows),
      "candidate_count":len(rows),"mandatory_work_item_count":len(rows),"source_population_unique_verified":True,"duplicate_source_case_ids":0,"candidate_jsonl":str(output),"candidate_jsonl_sha256":output_sha,
      "m01_training":{"corpus_sha256":sha(Path(args.training_corpus).read_bytes()),"receipt_sha256":training["receipt_sha256"],"model_artifact_sha256":model_sha,"encoder_sha256":trained.get("encoder_sha256"),"validation_metrics":trained.get("validation_metrics"),"independent_attestation":"NOT_PERFORMED"},
      "m03_dependency_preflight":graph,"counts":dict(counts),"by_source_domain":dict(domains),"by_m01_family":dict(families),
      "c05_executable_plans_created":0,"negative_controls_authored":0,"boundary_controls_authored":0,"c05_execution_authorized":0,
      "certification_status":"NOT_CERTIFIED","terminal_state":"MANDATORY_WORK_ORDERS_PERSISTED_PENDING_EXECUTABLE_PLANS_CONTROLS_AND_C05_COMPILATION"}
    summary_path.parent.mkdir(parents=True,exist_ok=True); summary_path.write_text(json.dumps(summary,indent=2,sort_keys=True,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"candidate_count":len(rows),"counts":dict(counts),"by_m01_family":dict(families),"candidate_jsonl_sha256":output_sha,"certification_status":"NOT_CERTIFIED"},sort_keys=True))
    return 0

if __name__=="__main__": raise SystemExit(main())
