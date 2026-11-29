#!/usr/bin/env python3
"""UF V1 runtime: validate mission requests and generate deterministic, non-executing plans."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FAMILIES = {f"F{i:02d}" for i in range(1, 15)}
ENGINES = {f"M{i:02d}" for i in range(1, 28)}
DOMAINS = {f"D{i:02d}" for i in range(1, 9)}
CONTRACTS = {f"C{i:02d}" for i in range(1, 13)}
OPERATIONS = {"manufacture": "O01", "repair": "O02", "optimize": "O03", "refine": "O04", "integrate": "O05"}

FAMILY_ENGINES = {
    "F01": ["M05", "M10", "M15", "M16"],
    "F02": ["M04", "M10", "M14", "M16"],
    "F03": ["M06", "M08", "M19", "M20"],
    "F04": ["M07", "M08", "M14"],
    "F05": ["M07", "M22", "M24"],
    "F06": ["M09", "M11", "M14"],
    "F07": ["M22", "M23", "M24"],
    "F08": ["M03", "M15", "M18"],
    "F09": ["M12", "M14", "M15"],
    "F10": ["M09", "M22", "M14"],
    "F11": ["M03", "M10", "M18"],
    "F12": ["M02", "M11", "M14"],
    "F13": ["M02", "M03", "M15", "M18"],
    "F14": ["M25", "M26", "M27"],
}
OPERATION_ENGINES = {
    "manufacture": ["M04", "M14", "M17"],
    "repair": ["M12", "M14", "M17"],
    "optimize": ["M13", "M14", "M17"],
    "refine": ["M13", "M14", "M17"],
    "integrate": ["M03", "M11", "M14", "M17"],
}
OPERATION_CONTRACTS = {
    "manufacture": ["C01", "C02", "C03", "C04", "C10"],
    "repair": ["C01", "C04", "C05", "C10"],
    "optimize": ["C01", "C04", "C08", "C10"],
    "refine": ["C01", "C04", "C07", "C10"],
    "integrate": ["C01", "C03", "C04", "C06", "C10"],
}
DOMAIN_BY_FAMILY = {
    "F01": ["D01", "D03"], "F02": ["D01"], "F03": ["D01", "D02", "D04"],
    "F04": ["D01", "D04", "D06"], "F05": ["D01", "D06", "D07"],
    "F06": ["D01", "D02", "D04"], "F07": ["D01", "D02"],
    "F08": ["D01", "D03"], "F09": ["D01", "D03"],
    "F10": ["D06", "D07", "D08"], "F11": ["D01", "D03"],
    "F12": ["D01", "D03"], "F13": ["D02", "D03", "D05"],
    "F14": ["D07"],
}


class MissionError(ValueError):
    """Raised when a mission fails closed validation."""


def _unique_valid(values: Any, allowed: set[str], field: str, required: bool = True) -> list[str]:
    if not isinstance(values, list) or (required and not values):
        raise MissionError(f"{field} must be a non-empty array")
    if any(not isinstance(item, str) or item not in allowed for item in values):
        invalid = [item for item in values if not isinstance(item, str) or item not in allowed]
        raise MissionError(f"{field} contains invalid identifiers: {invalid}")
    if len(set(values)) != len(values):
        raise MissionError(f"{field} contains duplicate identifiers")
    return values


def validate_mission(mission: Any) -> dict[str, Any]:
    if not isinstance(mission, dict):
        raise MissionError("mission root must be a JSON object")
    required_text = ("mission_id", "title", "objective")
    for field in required_text:
        if not isinstance(mission.get(field), str) or not mission[field].strip():
            raise MissionError(f"{field} must be a non-empty string")
    if not re.fullmatch(r"UF-PROJ-[0-9]{4,}", mission["mission_id"]):
        raise MissionError("mission_id must follow UF-PROJ-NNNN")
    operation = mission.get("operation")
    if operation not in OPERATIONS:
        raise MissionError(f"operation must be one of: {', '.join(OPERATIONS)}")
    families = _unique_valid(mission.get("product_families"), FAMILIES, "product_families")
    domains = _unique_valid(mission.get("knowledge_domains"), DOMAINS, "knowledge_domains")
    criteria = mission.get("acceptance_criteria")
    if not isinstance(criteria, list) or not criteria or any(not isinstance(x, str) or not x.strip() for x in criteria):
        raise MissionError("acceptance_criteria must contain at least one non-empty criterion")
    constraints = mission.get("constraints", [])
    if not isinstance(constraints, list) or any(not isinstance(x, str) for x in constraints):
        raise MissionError("constraints must be an array of strings")
    source = mission.get("source_artifact")
    if operation in {"repair", "optimize", "refine", "integrate"} and (not isinstance(source, dict) or not source.get("uri") or not source.get("version")):
        raise MissionError(f"{operation} requires source_artifact.uri and source_artifact.version")
    return {
        "mission_id": mission["mission_id"], "title": mission["title"].strip(),
        "objective": mission["objective"].strip(), "operation": operation,
        "operation_id": OPERATIONS[operation], "product_families": families,
        "knowledge_domains": domains, "acceptance_criteria": [x.strip() for x in criteria],
        "constraints": constraints, "source_artifact": source,
    }


def create_plan(mission: Any) -> dict[str, Any]:
    m = validate_mission(mission)
    engines = {"M01", "M02", "M03"}
    for family in m["product_families"]:
        engines.update(FAMILY_ENGINES[family])
    engines.update(OPERATION_ENGINES[m["operation"]])
    if "F14" in m["product_families"]:
        engines.update({"M25", "M26", "M27"})
    contracts = {"C01", "C04", "C12"}
    contracts.update(OPERATION_CONTRACTS[m["operation"]])
    if "F14" in m["product_families"]:
        contracts.add("C11")
    if "F07" in m["product_families"]:
        contracts.add("C09")
    if len(m["product_families"]) > 1:
        contracts.add("C12")
    plan = {
        "schema_version": "1.0",
        "factory": "UNIVERSAL TECHNOLOGY FACTORY",
        "plan_id": f"{m['mission_id']}-PLAN-001",
        "mission": m,
        "selected_engines": sorted(engines),
        "knowledge_domains": m["knowledge_domains"],
        "contracts": sorted(contracts),
        "workflow": [
            {"stage": "REQUEST_VALIDATION", "gate": "PASS"},
            {"stage": "SPECIFICATION_AND_ACCEPTANCE", "gate": "REQUIRED"},
            {"stage": "BASELINE_AND_CHECKPOINT", "gate": "REQUIRED"},
            {"stage": "DEPENDENCY_AND_RESOURCE_PREFLIGHT", "gate": "REQUIRED"},
            {"stage": "AUTHORIZED_EXECUTION", "gate": "NOT_AUTHORIZED_BY_PLANNING"},
            {"stage": "TESTING_AND_EVIDENCE", "gate": "REQUIRED"},
            {"stage": "INDEPENDENT_VALIDATION", "gate": "REQUIRED"},
            {"stage": "CERTIFICATION_DECISION", "gate": "EVIDENCE_DEPENDENT"},
        ],
        "execution_authorized": False,
        "certification_status": "NOT_APPLICABLE",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    canonical = json.dumps(plan, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    plan["plan_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return plan


def verify_plan(plan: Any) -> bool:
    if not isinstance(plan, dict) or not isinstance(plan.get("plan_sha256"), str):
        raise MissionError("plan or plan_sha256 is missing")
    candidate = dict(plan)
    expected = candidate.pop("plan_sha256")
    canonical = json.dumps(candidate, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    actual = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if actual != expected:
        raise MissionError("plan integrity check failed")
    if plan.get("execution_authorized") is not False:
        raise MissionError("generated plans must not authorize execution")
    return True


def scaffold_project(mission: Any, workspace_root: Path) -> Path:
    """Atomically create an isolated, non-executable workspace for a validated mission."""
    normalized = validate_mission(mission)
    plan = create_plan(mission)
    root = workspace_root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    project_id = normalized["mission_id"]
    target = root / project_id
    if target.exists():
        raise MissionError(f"project workspace already exists: {target}")
    stage = Path(tempfile.mkdtemp(prefix=f".{project_id}.staging-", dir=root))
    try:
        manifest = {
            "schema_version": "1.0",
            "project_id": project_id,
            "factory": "UNIVERSAL TECHNOLOGY FACTORY",
            "lifecycle_state": "SPECIFIED",
            "operation": normalized["operation"],
            "product_families": normalized["product_families"],
            "selected_engines": plan["selected_engines"],
            "contracts": plan["contracts"],
            "execution_authorized": False,
            "certification_status": "NOT_APPLICABLE",
            "artifacts": [
                {"path": "mission.json", "role": "validated_mission"},
                {"path": "plan.json", "role": "factory_plan"},
                {"path": "project.manifest.json", "role": "workspace_manifest"},
            ],
            "evidence": [],
        }
        files = {
            "mission.json": mission,
            "plan.json": plan,
            "project.manifest.json": manifest,
        }
        for name, value in files.items():
            (stage / name).write_text(
                json.dumps(value, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        readme = (
            f"# {normalized['title']}\n\n"
            f"Project ID: `{project_id}`\n\n"
            f"{normalized['objective']}\n\n"
            "## Factory state\n\n"
            "- Lifecycle: `SPECIFIED`\n"
            "- Execution: `LOCKED`\n"
            "- Certification: `NOT_APPLICABLE`\n\n"
            "## Acceptance criteria\n\n"
            + "".join(f"- [ ] {item}\n" for item in normalized["acceptance_criteria"])
            + "\nThe workspace is a scaffold, not a completed product. "
              "No project code has been executed or certified.\n"
        )
        (stage / "README.md").write_text(readme, encoding="utf-8")
        # Atomic same-filesystem rename: an existing project is never overwritten.
        stage.rename(target)
        return target
    except Exception:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        raise



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan_cmd = sub.add_parser("plan", help="validate a mission and generate a non-executable plan")
    plan_cmd.add_argument("mission", type=Path)
    plan_cmd.add_argument("--out", type=Path, required=True)
    verify_cmd = sub.add_parser("verify", help="verify plan hash and execution lock")
    verify_cmd.add_argument("plan", type=Path)
    scaffold_cmd = sub.add_parser("scaffold", help="create an isolated project workspace without executing it")
    scaffold_cmd.add_argument("mission", type=Path)
    scaffold_cmd.add_argument("--workspace-root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            mission = json.loads(args.mission.read_text(encoding="utf-8"))
            result = create_plan(mission)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"UF PLAN CREATED: {result['plan_id']}")
            print(f"Engines: {', '.join(result['selected_engines'])}")
            print("Execution: LOCKED (planning only)")
        elif args.command == "verify":
            result = json.loads(args.plan.read_text(encoding="utf-8"))
            verify_plan(result)
            print(f"UF PLAN VERIFIED: {result['plan_id']}")
        else:
            mission = json.loads(args.mission.read_text(encoding="utf-8"))
            workspace = scaffold_project(mission, args.workspace_root)
            print(f"UF PROJECT SCAFFOLDED: {workspace}")
            print("Lifecycle: SPECIFIED | Execution: LOCKED | Certification: NOT_APPLICABLE")
        return 0
    except (OSError, json.JSONDecodeError, MissionError) as exc:
        print(f"UF FAIL-CLOSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
