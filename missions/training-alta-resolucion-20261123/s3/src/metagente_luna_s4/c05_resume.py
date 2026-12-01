"""Fail-closed reuse of previously executed C05 cases; never replays validated RUN_IDs."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

from .c05_validator import (
    EXPECTED,
    _load_source_validation_modules,
    _validate_repetition,
    validate,
)

REQUIRED_ARTIFACT_FILES = (
    "C05_EXECUTABLE_PLANS.jsonl",
    "C05_POPULATION_LEDGER.jsonl",
    "C05_POPULATION_REPORT.json",
    "C05_POPULATION_EVIDENCE",
    "C05_SEED_0254_EVIDENCE/run-summary.json",
)

def read_jsonl(path: Path) -> list[dict]:
    rows=[]
    for number,line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
        if not line.strip(): continue
        value=json.loads(line)
        if not isinstance(value,dict): raise TypeError(f"{path}:{number}: expected object")
        rows.append(value)
    return rows

def current_module_sha256(module_name: str) -> str | None:
    """Resolve a persisted Python module identity to the current source bytes."""
    if not isinstance(module_name, str) or not module_name or any(
        not part.isidentifier() for part in module_name.split(".")
    ):
        return None
    source_root = Path(os.environ.get("C05_SOURCE_PYTHONPATH", Path(__file__).resolve().parents[2] / "src"))
    source_path = source_root.joinpath(*module_name.split(".")).with_suffix(".py")
    if not source_path.is_file():
        return None
    return sha256_file(source_path)

def _validation_source_drift_reasons() -> list[str]:
    """Detect validator/control code changes since the source revision that produced prior evidence."""
    historical_value = os.environ.get("C05_VALIDATION_PYTHONPATH")
    current_value = os.environ.get("C05_SOURCE_PYTHONPATH")
    if not historical_value:
        return []
    if not current_value:
        return ["CURRENT_VALIDATION_SOURCE_ROOT_MISSING"]
    historical_root = Path(historical_value)
    current_root = Path(current_value)
    reasons = []
    for module_name in ("controls", "independent_validator", "isolation"):
        historical_path = historical_root / "metagente_luna_s4" / f"{module_name}.py"
        current_path = current_root / "metagente_luna_s4" / f"{module_name}.py"
        if not historical_path.is_file() or not current_path.is_file():
            reasons.append(f"VALIDATION_MODULE_MISSING:{module_name}")
            continue
        if sha256_file(historical_path) != sha256_file(current_path):
            reasons.append(f"VALIDATION_MODULE_CHANGED:{module_name}")
    historical_validator = historical_root / "metagente_luna_s4" / "c05_validator.py"
    current_validator = Path(__file__).with_name("c05_validator.py")
    if not historical_validator.is_file():
        reasons.append("VALIDATION_MODULE_MISSING:c05_validator")
    elif sha256_file(historical_validator) != sha256_file(current_validator):
        reasons.append("C05_VALIDATOR_IMPLEMENTATION_CHANGED")
    return reasons


def _read_run_module_provenance(run: dict, evidence_root: Path) -> dict | None:
    artifacts = run.get("artifacts")
    reference = artifacts.get("oracle") if isinstance(artifacts, dict) else None
    relative = reference.get("path") if isinstance(reference, dict) else None
    expected_digest = reference.get("sha256") if isinstance(reference, dict) else None
    if not isinstance(relative, str) or not isinstance(expected_digest, str):
        return None
    root = evidence_root.resolve()
    path = (root / relative).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    if not path.is_file() or sha256_file(path) != expected_digest:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None

def canonical(value: dict) -> bytes:
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")

def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def tree_sha256(root: Path) -> str:
    digest=hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        relative=path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8")+b"\0")
        digest.update(bytes.fromhex(sha256_file(path)))
    return digest.hexdigest()

def validate_seed_evidence(seed_root: Path) -> dict:
    summary_path=seed_root/"run-summary.json"
    summary=json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("case_id")!="MGL5-INF-0254" or summary.get("evidence_status")!="AUTHENTIC_HOSTED_EXECUTION_NON_CERTIFYING":
        raise ValueError("historical seed evidence identity/status mismatch")
    runs=summary.get("runs")
    expected=["NORMAL","NORMAL","NORMAL","NEGATIVE","BOUNDARY"]
    if not isinstance(runs,list) or len(runs)!=5:
        raise ValueError("historical seed must contain exactly five runs")
    seen=set()
    for item,kind in zip(runs,expected,strict=True):
        if item.get("kind")!=kind: raise ValueError("historical seed run order/kind mismatch")
        record=item.get("result",{})
        persisted=record.get("persisted_evidence")
        if not isinstance(persisted,dict): raise TypeError("seed run lacks persisted byte evidence")
        rep=dict(persisted); rep["kind"]=kind
        errors=_validate_repetition(rep,seed_root,"MGL5-INF-0254")
        if errors: raise ValueError("seed evidence rejected: "+",".join(errors))
        run_id=rep.get("run_id")
        if not isinstance(run_id,str) or run_id in seen: raise ValueError("seed RUN_ID missing or duplicated")
        seen.add(run_id)
        if record.get("execution_status")!="PASS" or record.get("result_status")!="PASS":
            raise ValueError("historical seed contains a non-PASS run")
        if not isinstance(record.get("oracle_result"),dict) or record["oracle_result"].get("ok") is not True:
            raise ValueError("historical seed oracle did not PASS")
    if runs[3]["result"].get("observed",{}).get("rejected") is not True:
        raise ValueError("historical seed negative control did not reject")
    return {"case_id":"MGL5-INF-0254","run_count":5,"run_ids_sha256":hashlib.sha256("\n".join(sorted(seen)).encode()).hexdigest(),
            "summary_sha256":sha256_file(summary_path),"evidence_tree_sha256":tree_sha256(seed_root)}

def select_reusable_rows(current_plans: list[dict], previous_plans: list[dict], previous_rows: list[dict], evidence_root: Path | None = None) -> dict:
    def index(items,label):
        result={}
        for row in items:
            case_id=row.get("CASE_ID")
            if not isinstance(case_id,str) or case_id in result: raise ValueError(label+" has invalid/duplicate CASE_ID")
            result[case_id]=row
        return result
    current=index(current_plans,"current plans")
    old=index(previous_plans,"previous plans")
    ledger=index(previous_rows,"previous ledger")
    if [row.get("CASE_ID") for row in previous_rows] != EXPECTED:
        raise ValueError("previous ledger is not the complete ordered INF-0001..INF-1000 population")
    if not old: raise ValueError("previous artifact has no executable plans")
    changed_plans=set()
    for case_id,plan in old.items():
        if case_id not in current: raise ValueError("previously executed plan disappeared: "+case_id)
        if canonical(plan)!=canonical(current[case_id]):
            changed=sorted(key for key in set(plan)|set(current[case_id])
                if canonical({"value":plan.get(key)})!=canonical({"value":current[case_id].get(key)}))
            changed_plans.add(case_id)
            print("C05_PRIOR_PLAN_INVALIDATED="+json.dumps({"case_id":case_id,
                "differing_top_level_fields":changed,
                "prior_sha256":hashlib.sha256(canonical(plan)).hexdigest(),
                "current_sha256":hashlib.sha256(canonical(current[case_id])).hexdigest()},sort_keys=True))
    reused={}
    invalid_reasons={}
    def invalidate(case_id,reason):
        invalid_reasons.setdefault(case_id,set()).add(reason)
    validation_drift = _validation_source_drift_reasons()
    for reason in validation_drift:
        for case_id in old:
            invalidate(case_id, reason)
    for case_id,row in ledger.items():
        status=row.get("execution_status")
        if status=="NOT_RUN":
            if case_id in old: raise ValueError("previous executable plan was not executed: "+case_id)
            continue
        if case_id not in old: raise ValueError("ledger contains execution without matching prior plan: "+case_id)
        if case_id in changed_plans:
            invalidate(case_id,"PLAN_CHANGED")
        if status!="PASS" or row.get("contract_status")!="PASS":
            invalidate(case_id,"PRIOR_EXECUTION_NOT_PASS")
            continue
        repetitions=row.get("repetitions",[])
        controls=row.get("controls",[])
        if len(repetitions)!=3 or len(controls)!=2:
            invalidate(case_id,"RUN_COUNT_MISMATCH")
            continue
        runs=repetitions+controls
        if evidence_root is not None:
            for run in runs:
                provenance=_read_run_module_provenance(run,evidence_root)
                if provenance is None:
                    invalidate(case_id,"SOURCE_PROVENANCE_MISSING_OR_INVALID")
                    continue
                for module_key, digest_key, reason in (
                    ("producer_module", "producer_source_sha256", "PRODUCER_SOURCE_CHANGED"),
                    ("oracle_module", "oracle_source_sha256", "ORACLE_SOURCE_CHANGED"),
                ):
                    module_name=provenance.get(module_key)
                    recorded_digest=provenance.get(digest_key)
                    current_digest=current_module_sha256(module_name) if isinstance(module_name,str) else None
                    if current_digest is None or current_digest != recorded_digest:
                        invalidate(case_id,reason)
        run_ids=[x.get("run_id") for x in runs]
        if len(set(run_ids))!=5 or any(not isinstance(x,str) or not x for x in run_ids):
            invalidate(case_id,"RUN_ID_INVALID")
            continue
        if any(x.get("execution_status")!="PASS" for x in runs):
            invalidate(case_id,"SUBRUN_NOT_PASS")
            continue
        if row.get("independent_validation",{}).get("status")!="PASS":
            invalidate(case_id,"INDEPENDENT_VALIDATION_MISSING")
            continue
        evaluation=row.get("contract_evaluation",{})
        if evaluation.get("normal_repetitions_pass") is not True or evaluation.get("controls_pass") is not True:
            invalidate(case_id,"CONTRACT_EVALUATION_INCOMPLETE")
            continue
        if case_id not in invalid_reasons and case_id not in changed_plans:
            reused[case_id]=row
    if set(reused)!=(set(old)-set(invalid_reasons)):
        raise ValueError("previous executable plan set and reusable PASS ledger set differ")
    reason_counts={}
    for reasons in invalid_reasons.values():
        for reason in reasons: reason_counts[reason]=reason_counts.get(reason,0)+1
    print("C05_PRIOR_EVIDENCE_REUSE_PARTITION="+json.dumps({
        "previous_plans":len(old),"reusable":len(reused),"reexecution_required":len(invalid_reasons),
        "reason_counts":reason_counts,
        "invalidated_case_ids_sha256":hashlib.sha256("\\n".join(sorted(invalid_reasons)).encode()).hexdigest()
    },sort_keys=True))
    return reused

def _validate_with_historical_source(rows: list[dict], evidence_root: Path) -> dict:
    """Reproduce a historical report with the exact validator and package sources that created it."""
    source_root_value = os.environ.get("C05_VALIDATION_PYTHONPATH")
    if not source_root_value:
        return validate(rows, evidence_root=evidence_root)
    source_root = Path(source_root_value)
    validator_path = source_root / "metagente_luna_s4" / "c05_validator.py"
    if not validator_path.is_file():
        raise FileNotFoundError(f"historical C05 validator missing: {validator_path}")

    prefixes = ("metagente_luna_s4", "metagente_luna_s3")
    saved_modules = {
        name: module
        for name, module in sys.modules.items()
        if any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes)
    }
    saved_paths = {
        prefix: list(getattr(saved_modules[prefix], "__path__", []))
        for prefix in prefixes
        if prefix in saved_modules
    }
    saved_sys_path = list(sys.path)
    try:
        sys.path.insert(0, str(source_root))
        for prefix in prefixes:
            package = sys.modules.get(prefix)
            if package is not None and hasattr(package, "__path__"):
                package.__path__ = [str(source_root / prefix)]
        _load_source_validation_modules()
        module_name = "metagente_luna_s4._historical_c05_validator"
        spec = importlib.util.spec_from_file_location(module_name, validator_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load historical C05 validator: {validator_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        historical_validate = getattr(module, "validate", None)
        if not callable(historical_validate):
            raise TypeError("historical C05 validator has no validate function")
        return historical_validate(rows, evidence_root=evidence_root)
    finally:
        for name in list(sys.modules):
            if any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes):
                if name not in saved_modules:
                    del sys.modules[name]
        sys.modules.update(saved_modules)
        for prefix, package_path in saved_paths.items():
            package = sys.modules.get(prefix)
            if package is not None:
                package.__path__ = package_path
        sys.path[:] = saved_sys_path

def validate_previous_population(current_plans: list[dict], previous_plans: list[dict], previous_rows: list[dict],
                                  previous_report: dict, evidence_root: Path) -> tuple[dict,dict]:
    recomputed=_validate_with_historical_source(previous_rows,evidence_root)
    for key in ("expected","rows","authentic_results","not_run","contractual_pass","operation_passed","execution_outcomes","c05_passed","c05_status"):
        if previous_report.get(key)!=recomputed.get(key):
            raise ValueError(
                "historical report disagrees with byte-recomputed evidence: "
                + key
                + f"; historical={previous_report.get(key)!r}; recomputed={recomputed.get(key)!r}"
            )
    if recomputed["c05_passed"] is not False or recomputed["c05_status"]!="NOT_PASSED":
        raise ValueError("historical partial evidence must remain explicitly non-certifying")
    if recomputed["not_run"]!=1000-len(previous_plans):
        raise ValueError("historical executable-plan/NOT_RUN population mismatch")
    outcomes=recomputed["execution_outcomes"]
    executed_count=sum(outcomes.get(k,0) for k in ("PASS","FAIL","BLOCKED","INCONCLUSIVE"))
    if executed_count!=len(previous_plans):
        raise ValueError("historical ledger does not account for every compiled executable plan")
    previous_ids={row["CASE_ID"] for row in previous_plans}
    ledger_by_id={row["CASE_ID"]:row for row in previous_rows}
    not_run_ids={case_id for case_id,row in ledger_by_id.items() if row.get("execution_status")=="NOT_RUN"}
    if not_run_ids != (set(EXPECTED)-previous_ids):
        raise ValueError("historical NOT_RUN population does not exactly match unplanned cases")
    rejected_by_id={item["case_id"]:item["reasons"] for item in recomputed["rejected"]}
    if any(rejected_by_id.get(case_id)!=["case-not-executed"] for case_id in not_run_ids):
        raise ValueError("historical NOT_RUN cases do not have exact source-bound blocker status")
    executed_rejected=set(rejected_by_id)-not_run_ids
    for case_id in executed_rejected:
        row=ledger_by_id.get(case_id,{})
        if row.get("execution_status")=="PASS" and row.get("contract_status")=="PASS":
            raise ValueError("historical artifact contains a claimed PASS with rejected evidence: "+case_id)
    reusable=select_reusable_rows(current_plans,previous_plans,previous_rows,evidence_root=evidence_root)
    return reusable,recomputed

def build_artifact_report(artifact_root: Path, *, run_id: int, artifact_id: int, artifact_name: str,
                          artifact_digest: str, source_head_sha: str, current_plans: list[dict] | None = None,
                          batch_new_executions: int = 0) -> dict:
    missing=[name for name in REQUIRED_ARTIFACT_FILES if not (artifact_root/name).exists()]
    if missing: raise ValueError("previous artifact incomplete: "+",".join(missing))
    previous_plans=read_jsonl(artifact_root/"C05_EXECUTABLE_PLANS.jsonl")
    previous_rows=read_jsonl(artifact_root/"C05_POPULATION_LEDGER.jsonl")
    previous_report=json.loads((artifact_root/"C05_POPULATION_REPORT.json").read_text(encoding="utf-8"))
    reusable,recomputed=validate_previous_population(current_plans or previous_plans,previous_plans,previous_rows,
        previous_report,artifact_root/"C05_POPULATION_EVIDENCE")
    seed=validate_seed_evidence(artifact_root/"C05_SEED_0254_EVIDENCE")
    current_count=len(current_plans) if current_plans is not None else len(previous_plans)
    if current_count<len(previous_plans): raise ValueError("current plan population regressed")
    invalidated=sorted({row["CASE_ID"] for row in previous_plans}-set(reusable))
    return {
        "schema":"louksna.c05.resumable-artifact.v1","result":"PASS",
        "source_run_id":run_id,"artifact_id":artifact_id,"artifact_name":artifact_name,
        "artifact_digest":artifact_digest,"source_head_sha":source_head_sha,
        "previous_plan_count":len(previous_plans),"current_plan_count":current_count,
        "new_plan_count":current_count-len(previous_plans)+len(invalidated),
        "reexecution_required_count":len(invalidated),"invalidated_case_ids":invalidated,
        "invalidated_case_ids_sha256":hashlib.sha256("\n".join(invalidated).encode()).hexdigest(),
        "not_yet_planned_count":1000-current_count,
        "reusable_pass_count":len(reusable),"reusable_case_ids_sha256":hashlib.sha256("\n".join(sorted(reusable)).encode()).hexdigest(),
        "ledger_sha256":sha256_file(artifact_root/"C05_POPULATION_LEDGER.jsonl"),
        "plans_sha256":sha256_file(artifact_root/"C05_EXECUTABLE_PLANS.jsonl"),
        "population_report_sha256":sha256_file(artifact_root/"C05_POPULATION_REPORT.json"),
        "population_evidence_tree_sha256":tree_sha256(artifact_root/"C05_POPULATION_EVIDENCE"),
        "seed":seed,"batch_new_executions":batch_new_executions,
        "recomputed_population":{"authentic_results":recomputed["authentic_results"],"not_run":recomputed["not_run"],
            "contractual_pass":recomputed["contractual_pass"],"operation_passed":recomputed["operation_passed"],
            "execution_outcomes":recomputed["execution_outcomes"],"c05_status":"NOT_PASSED"},
        "certification":"NOT_GRANTED"
    }

def verify_artifact_report(artifact_root: Path, report: dict, current_plans: list[dict] | None = None) -> dict:
    actual=build_artifact_report(artifact_root,run_id=report["source_run_id"],artifact_id=report["artifact_id"],
        artifact_name=report["artifact_name"],artifact_digest=report["artifact_digest"],
        source_head_sha=report["source_head_sha"],current_plans=current_plans,batch_new_executions=report.get("batch_new_executions",0))
    for key in ("schema","result","source_run_id","artifact_id","artifact_name","artifact_digest","source_head_sha",
                "previous_plan_count","current_plan_count","new_plan_count","not_yet_planned_count",
                "reusable_pass_count","reexecution_required_count","invalidated_case_ids","invalidated_case_ids_sha256",
                "ledger_sha256","plans_sha256","population_report_sha256",
                "population_evidence_tree_sha256","seed","recomputed_population","certification"):
        if actual.get(key)!=report.get(key): raise ValueError("resume artifact report mismatch: "+key)
    return actual
