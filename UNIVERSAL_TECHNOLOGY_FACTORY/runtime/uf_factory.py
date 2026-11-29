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



def manufacture_python_software(mission: Any, workspace_root: Path) -> Path:
    """Generate a runnable Python CLI project for the software family (F02)."""
    normalized = validate_mission(mission)
    if normalized["operation"] != "manufacture" or normalized["product_families"] != ["F02"]:
        raise MissionError("python-software adapter requires operation=manufacture and product_families=['F02']")
    project = scaffold_project(mission, workspace_root)
    package = "uf_" + normalized["mission_id"].lower().replace("-", "_")
    source_dir = project / "src" / package
    tests_dir = project / "tests"
    try:
        source_dir.mkdir(parents=True)
        tests_dir.mkdir(parents=True)
        (source_dir / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
        title_literal = repr(normalized["title"])
        objective_literal = repr(normalized["objective"])
        (source_dir / "cli.py").write_text(
            "PROJECT_TITLE = " + title_literal + "\n"
            "PROJECT_OBJECTIVE = " + objective_literal + "\n\n"
            "def main() -> int:\n"
            "    print(PROJECT_TITLE)\n"
            "    print(PROJECT_OBJECTIVE)\n"
            "    return 0\n\n"
            "if __name__ == '__main__':\n"
            "    raise SystemExit(main())\n",
            encoding="utf-8",
        )
        (source_dir / "__main__.py").write_text(
            "from .cli import main\n\nraise SystemExit(main())\n",
            encoding="utf-8",
        )
        (tests_dir / "test_generated_project.py").write_text(
            "import unittest\n"
            "from " + package + ".cli import PROJECT_TITLE, PROJECT_OBJECTIVE\n\n"
            "class GeneratedProjectTests(unittest.TestCase):\n"
            "    def test_generated_project_metadata(self):\n"
            "        self.assertEqual(PROJECT_TITLE, " + title_literal + ")\n"
            "        self.assertEqual(PROJECT_OBJECTIVE, " + objective_literal + ")\n",
            encoding="utf-8",
        )
        (project / "pyproject.toml").write_text(
            "[build-system]\nrequires = [\"setuptools>=68\"]\nbuild-backend = \"setuptools.build_meta\"\n\n"
            "[project]\nname = \"" + package + "\"\nversion = \"0.1.0\"\n"
            "description = " + repr(normalized["objective"]) + "\nrequires-python = \">=3.10\"\n\n"
            "[project.scripts]\n" + package + " = \"" + package + ".cli:main\"\n\n"
            "[tool.setuptools]\npackage-dir = {\"\" = \"src\"}\n\n"
            "[tool.setuptools.packages.find]\nwhere = [\"src\"]\n",
            encoding="utf-8",
        )
        manifest_path = project / "project.manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["factory_adapter"] = "python-software-v1"
        manifest["artifacts"].extend([
            {"path": "pyproject.toml", "role": "python_build_configuration"},
            {"path": "src/" + package + "/__init__.py", "role": "python_package"},
            {"path": "src/" + package + "/cli.py", "role": "cli_entrypoint"},
            {"path": "src/" + package + "/__main__.py", "role": "module_entrypoint"},
            {"path": "tests/test_generated_project.py", "role": "generated_smoke_test"},
        ])
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (project / "README.md").write_text(
            f"# {normalized['title']}\n\n{normalized['objective']}\n\n"
            "## Generated Python software\n\n"
            f"Package: `{package}`\n\n"
            "Run locally with `python -m " + package + "`.\n"
            "Run tests with `python -m pytest`.\n\n"
            "The factory generated source and test artifacts. This pipeline did not execute the generated code "
            "or certify the resulting product.\n",
            encoding="utf-8",
        )
        return project
    except Exception:
        shutil.rmtree(project, ignore_errors=True)
        raise




def manufacture_data_knowledge(mission: Any, workspace_root: Path) -> Path:
    """Generate a data/knowledge project with schema and validation artifacts (F06)."""
    normalized = validate_mission(mission)
    if normalized["operation"] != "manufacture" or normalized["product_families"] != ["F06"]:
        raise MissionError("data-knowledge adapter requires operation=manufacture and product_families=['F06']")
    project = scaffold_project(mission, workspace_root)
    try:
        schemas = project / "schemas"
        source = project / "src" / "uf_data_project"
        tests = project / "tests"
        schemas.mkdir()
        source.mkdir(parents=True)
        tests.mkdir()
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": normalized["title"] + " record",
            "type": "object",
            "additionalProperties": True,
        }
        (schemas / "record.schema.json").write_text(
            json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (project / "data.json").write_text("[]\n", encoding="utf-8")
        (source / "__init__.py").write_text("", encoding="utf-8")
        (source / "validation.py").write_text(
            "def validate_records(records):\n"
            "    if not isinstance(records, list):\n"
            "        raise ValueError('records must be a list')\n"
            "    if any(not isinstance(record, dict) for record in records):\n"
            "        raise ValueError('every record must be an object')\n"
            "    return True\n",
            encoding="utf-8",
        )
        (tests / "test_validation.py").write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
            "from uf_data_project.validation import validate_records\n\n"
            "def test_accepts_object_records():\n"
            "    assert validate_records([{'id': 1}]) is True\n\n"
            "def test_rejects_non_object_records():\n"
            "    try:\n"
            "        validate_records(['invalid'])\n"
            "    except ValueError:\n"
            "        return\n"
            "    raise AssertionError('invalid record accepted')\n",
            encoding="utf-8",
        )
        manifest_path = project / "project.manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["factory_adapter"] = "data-knowledge-v1"
        manifest["artifacts"].extend([
            {"path": "schemas/record.schema.json", "role": "json_schema"},
            {"path": "data.json", "role": "initial_dataset"},
            {"path": "src/uf_data_project/validation.py", "role": "record_validator"},
            {"path": "tests/test_validation.py", "role": "validator_tests"},
        ])
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (project / "README.md").write_text(
            f"# {normalized['title']}\n\n{normalized['objective']}\n\n"
            "## Data/knowledge product\n\n"
            "- JSON Schema: schemas/record.schema.json\n"
            "- Initial dataset: data.json\n"
            "- Validator: src/uf_data_project/validation.py\n"
            "- Tests: tests/test_validation.py\n\n"
            "The adapter creates a neutral record schema; domain-specific fields must be specified "
            "before the dataset can be considered complete. Generated code is not executed or certified.\n",
            encoding="utf-8",
        )
        return project
    except Exception:
        shutil.rmtree(project, ignore_errors=True)
        raise




def validate_workspace(workspace: Path) -> dict[str, Any]:
    """Run non-executing structural and SHA-256 validation; never certifies a product."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    mission_path = root / "mission.json"
    plan_path = root / "plan.json"
    for required in (manifest_path, mission_path, plan_path):
        if not required.is_file():
            raise MissionError(f"workspace is missing required artifact: {required.name}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mission = json.loads(mission_path.read_text(encoding="utf-8"))
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    normalized = validate_mission(mission)
    verify_plan(plan)
    if plan.get("mission") != normalized or plan.get("plan_id") != f"{normalized['mission_id']}-PLAN-001":
        raise MissionError("plan mission does not match workspace mission")
    if manifest.get("project_id") != normalized["mission_id"]:
        raise MissionError("manifest project_id does not match mission")
    if manifest.get("execution_authorized") is not False:
        raise MissionError("workspace execution lock is not enforced")
    if manifest.get("certification_status") not in {"NOT_APPLICABLE", "NOT_CERTIFIED"}:
        raise MissionError("workspace has an invalid or prematurely advanced certification state")
    recorded = manifest.get("artifact_hashes")
    if not isinstance(recorded, dict) or not {"mission.json", "plan.json", "README.md"}.issubset(recorded):
        raise MissionError("workspace is not sealed with the required core artifacts; run seal-workspace first")
    checked = []
    for relative, expected in sorted(recorded.items()):
        rel = Path(relative)
        if rel.is_absolute() or ".." in rel.parts or not isinstance(expected, str):
            raise MissionError(f"unsafe or malformed artifact hash entry: {relative}")
        candidate = (root / rel).resolve()
        if root not in candidate.parents or not candidate.is_file():
            raise MissionError(f"artifact is missing or escapes workspace: {relative}")
        actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
        if actual != expected:
            raise MissionError(f"artifact integrity mismatch: {relative}")
        checked.append(relative)
    report = {
        "schema_version": "1.0",
        "project_id": normalized["mission_id"],
        "validation_type": "NON_EXECUTING_WORKSPACE_INTEGRITY",
        "result": "PASS",
        "checked_artifacts": checked,
        "execution_authorized": False,
        "certification_status": "NOT_CERTIFIED",
        "limitations": [
            "No generated code or binaries were executed",
            "No domain-specific product acceptance criterion was independently evaluated",
            "This report is not product certification",
        ],
    }
    evidence_dir = root / "evidence"
    evidence_dir.mkdir(exist_ok=True)
    (evidence_dir / "workspace-validation.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8"
    )
    return report


def seal_workspace(workspace: Path) -> dict[str, str]:
    """Record SHA-256 hashes for all current workspace files except mutable manifest/evidence."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not manifest_path.is_file():
        raise MissionError("workspace manifest is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("execution_authorized") is not False:
        raise MissionError("cannot seal a workspace without its execution lock")
    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise MissionError(f"refusing to seal a symbolic link: {path.relative_to(root)}")
        if not path.is_file() or path == manifest_path or "evidence" in path.relative_to(root).parts:
            continue
        relative = path.relative_to(root).as_posix()
        hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    if not hashes:
        raise MissionError("workspace contains no artifacts to seal")
    manifest["artifact_hashes"] = hashes
    manifest["artifact_integrity_status"] = "SEALED_SHA256"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return hashes




FAMILY_BLUEPRINTS = {
    "F01": ("operating-system", ["system/architecture.json", "system/build-plan.json", "security/threat-model.md"]),
    "F03": ("artificial-intelligence", ["ai/model-card.json", "ai/training-config.json", "ai/evaluation-plan.json"]),
    "F04": ("intelligent-agent", ["agent/agent-spec.json", "agent/tools.json", "agent/policy.md"]),
    "F05": ("chatbot", ["chatbot/conversation-spec.json", "chatbot/safety-policy.md", "chatbot/evaluation-cases.json"]),
    "F07": ("programming-language", ["language/grammar.ebnf", "language/semantics.json", "language/compiler-plan.json"]),
    "F08": ("infrastructure", ["infrastructure/topology.json", "infrastructure/deployment-plan.md", "infrastructure/security-controls.json"]),
    "F09": ("security", ["security/scope.json", "security/threat-model.md", "security/verification-plan.json"]),
    "F10": ("documentary-product", ["document/outline.md", "document/source-register.json", "document/review-checklist.md"]),
    "F11": ("automation", ["automation/workflow.json", "automation/permissions.json", "automation/rollback-plan.md"]),
    "F12": ("composite-product", ["integration/components.json", "integration/contracts.json", "integration/verification-plan.md"]),
    "F13": ("specialized-hardware", ["hardware/requirements.json", "hardware/bill-of-materials.json", "hardware/verification-plan.md"]),
    "F14": ("multimedia", ["media/storyboard.json", "media/asset-register.json", "media/render-spec.json"]),
}


def manufacture_family_template(mission: Any, workspace_root: Path) -> Path:
    """Generate a family-specific, auditable starter package for F01/F03-F05/F07-F14."""
    normalized = validate_mission(mission)
    if normalized["operation"] != "manufacture" or len(normalized["product_families"]) != 1:
        raise MissionError("family-template adapter requires one product family and operation=manufacture")
    family = normalized["product_families"][0]
    if family not in FAMILY_BLUEPRINTS:
        raise MissionError(f"no family-template adapter registered for {family}")
    product_kind, artifact_paths = FAMILY_BLUEPRINTS[family]
    project = scaffold_project(mission, workspace_root)
    try:
        artifact_records = []
        for relative in artifact_paths:
            path = project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if relative.endswith(".md"):
                content = (
                    f"# {path.stem.replace('-', ' ').title()}\n\n"
                    f"Product: {normalized['title']}\n\n"
                    f"Objective: {normalized['objective']}\n\n"
                    "## Required specification\n\n"
                    "Complete this document with mission-specific requirements and attach evidence.\n"
                )
            elif relative.endswith(".ebnf"):
                content = "(* Grammar starter: replace with a complete, versioned grammar. *)\n"
            else:
                content = json.dumps({
                    "schema_version": "1.0",
                    "product_family": family,
                    "product_kind": product_kind,
                    "mission_id": normalized["mission_id"],
                    "title": normalized["title"],
                    "objective": normalized["objective"],
                    "status": "TEMPLATE_REQUIRES_DOMAIN_SPECIFICATION",
                    "acceptance_criteria": normalized["acceptance_criteria"],
                }, indent=2, ensure_ascii=False) + "\n"
            path.write_text(content, encoding="utf-8")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            artifact_records.append({"path": relative, "role": product_kind + "_starter_artifact", "sha256": digest})
        manifest_path = project / "project.manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["factory_adapter"] = "family-template-v1"
        manifest["product_kind"] = product_kind
        manifest["artifacts"].extend(artifact_records)
        manifest["artifact_integrity"] = "SHA256_RECORDED"
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (project / "README.md").write_text(
            f"# {normalized['title']}\n\n{normalized['objective']}\n\n"
            f"Family: {family} — {product_kind}\n\n"
            "## Generated starter artifacts\n\n"
            + "".join(f"- `{item['path']}` — SHA-256: `{item['sha256']}`\n" for item in artifact_records)
            + "\nThis is a family-specific starter package, not a completed product. "
              "Domain design, implementation, execution, testing, independent validation and certification remain gated.\n",
            encoding="utf-8",
        )
        return project
    except Exception:
        shutil.rmtree(project, ignore_errors=True)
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
    manufacture_cmd = sub.add_parser("manufacture-python", help="generate a Python CLI product for family F02")
    manufacture_cmd.add_argument("mission", type=Path)
    manufacture_cmd.add_argument("--workspace-root", type=Path, required=True)
    data_cmd = sub.add_parser("manufacture-data", help="generate a data/knowledge product for family F06")
    data_cmd.add_argument("mission", type=Path)
    data_cmd.add_argument("--workspace-root", type=Path, required=True)
    template_cmd = sub.add_parser("manufacture-template", help="generate a family-specific starter package for F01/F03-F05/F07-F14")
    template_cmd.add_argument("mission", type=Path)
    template_cmd.add_argument("--workspace-root", type=Path, required=True)
    seal_cmd = sub.add_parser("seal-workspace", help="record SHA-256 hashes for generated workspace artifacts")
    seal_cmd.add_argument("workspace", type=Path)
    execute_cmd = sub.add_parser("execute-engine", help="execute one bounded engine adapter under explicit mission-scoped authorization")
    execute_cmd.add_argument("engine_id")
    execute_cmd.add_argument("mission_id")
    execute_cmd.add_argument("payload", type=Path)
    execute_cmd.add_argument("authorization", type=Path)
    execute_cmd.add_argument("--out", type=Path)
    pipeline_cmd = sub.add_parser("verify-python-product", help="authorized compile, test and deterministic package pipeline for trusted F02 workspace")
    pipeline_cmd.add_argument("workspace", type=Path)
    pipeline_cmd.add_argument("authorization", type=Path)
    pipeline_cmd.add_argument("--timeout", type=int, default=30)
    ingest_cmd = sub.add_parser("ingest-data", help="authorized F06 JSON dataset ingestion and M09 schema validation")
    ingest_cmd.add_argument("workspace", type=Path)
    ingest_cmd.add_argument("source", type=Path)
    ingest_cmd.add_argument("authorization", type=Path)
    model_cmd = sub.add_parser("train-model", help="authorized F03 bounded linear regression training and holdout evaluation")
    model_cmd.add_argument("workspace", type=Path)
    model_cmd.add_argument("dataset", type=Path)
    model_cmd.add_argument("authorization", type=Path)
    image_cmd = sub.add_parser("transform-image", help="authorized F14 P6 PPM pixel transformation through M25")
    image_cmd.add_argument("workspace", type=Path)
    image_cmd.add_argument("image", type=Path)
    image_cmd.add_argument("transform", choices=["flip_horizontal", "flip_vertical", "rotate_90_cw"])
    image_cmd.add_argument("authorization", type=Path)
    audio_cmd = sub.add_parser("normalize-audio", help="authorized F14 PCM WAV peak normalization through M26")
    audio_cmd.add_argument("workspace", type=Path)
    audio_cmd.add_argument("audio", type=Path)
    audio_cmd.add_argument("target_peak", type=float)
    audio_cmd.add_argument("authorization", type=Path)
    run_cmd = sub.add_parser("run-pipeline", help="orchestrate an implemented mission pipeline, seal outputs and validate workspace integrity")
    run_cmd.add_argument("workspace", type=Path)
    run_cmd.add_argument("operation", choices=["VERIFY_PYTHON_PRODUCT", "INGEST_DATASET", "TRAIN_LINEAR_REGRESSION", "TRAIN_LOGISTIC_CLASSIFIER", "RUN_AGENT_WORKFLOW", "RUN_CHAT_SESSION", "RENDER_DOCUMENT", "BUILD_CONTAINER_TOPOLOGY", "BUILD_INITRAMFS", "PROFILE_DATASET", "CREATE_HARDWARE_BOM", "RUN_AUTOMATION", "INTEGRATE_COMPONENTS", "COMPILE_EVALUATE_PROGRAM", "STATIC_SECURITY_SCAN", "TRANSFORM_IMAGE", "NORMALIZE_AUDIO", "PROBE_MP4_VIDEO"])
    run_cmd.add_argument("authorization", type=Path)
    run_cmd.add_argument("--input", type=Path)
    run_cmd.add_argument("--parameter")
    run_cmd.add_argument("--timeout", type=int, default=30)
    validate_cmd = sub.add_parser("validate-workspace", help="verify workspace structure, plan and artifact hashes without executing code")
    validate_cmd.add_argument("workspace", type=Path)
    acceptance_cmd = sub.add_parser("isolated-acceptance", help="run the workspace Python acceptance suite in a digest-pinned restricted container")
    acceptance_cmd.add_argument("workspace", type=Path)
    acceptance_cmd.add_argument("--timeout", type=int, default=300)
    acceptance_cmd.add_argument("--output-limit", type=int, default=1_000_000)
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
        elif args.command == "scaffold":
            mission = json.loads(args.mission.read_text(encoding="utf-8"))
            workspace = scaffold_project(mission, args.workspace_root)
            print(f"UF PROJECT SCAFFOLDED: {workspace}")
            print("Lifecycle: SPECIFIED | Execution: LOCKED | Certification: NOT_APPLICABLE")
        elif args.command == "manufacture-python":
            mission = json.loads(args.mission.read_text(encoding="utf-8"))
            workspace = manufacture_python_software(mission, args.workspace_root)
            print(f"UF PRODUCT GENERATED: {workspace}")
            print("Adapter: python-software-v1 | Execution: LOCKED | Certification: NOT_APPLICABLE")
        elif args.command == "manufacture-data":
            mission = json.loads(args.mission.read_text(encoding="utf-8"))
            workspace = manufacture_data_knowledge(mission, args.workspace_root)
            print(f"UF DATA PRODUCT GENERATED: {workspace}")
            print("Adapter: data-knowledge-v1 | Execution: LOCKED | Certification: NOT_APPLICABLE")
        elif args.command == "manufacture-template":
            mission = json.loads(args.mission.read_text(encoding="utf-8"))
            workspace = manufacture_family_template(mission, args.workspace_root)
            print(f"UF FAMILY STARTER GENERATED: {workspace}")
            print("Adapter: family-template-v1 | Execution: LOCKED | Certification: NOT_APPLICABLE")
        elif args.command == "execute-engine":
            sys.path.insert(0, str(ROOT))
            from runtime.engine_execution import execute_engine
            payload = json.loads(args.payload.read_text(encoding="utf-8"))
            authorization = json.loads(args.authorization.read_text(encoding="utf-8"))
            receipt = execute_engine(args.engine_id, args.mission_id, payload, authorization)
            rendered = json.dumps(receipt, indent=2, ensure_ascii=False) + "\n"
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(rendered, encoding="utf-8")
                print(f"UF ENGINE EXECUTION RECEIPT: {args.out}")
            else:
                print(rendered, end="")
        elif args.command == "verify-python-product":
            sys.path.insert(0, str(ROOT))
            from runtime.software_pipeline import verify_python_workspace
            authorization = json.loads(args.authorization.read_text(encoding="utf-8"))
            receipt = verify_python_workspace(args.workspace, authorization, args.timeout)
            print("UF F02 PIPELINE: " + receipt["result"] + " | tests executed | artifact SHA-256 " + receipt["artifact"]["sha256"])
        elif args.command == "ingest-data":
            sys.path.insert(0, str(ROOT))
            from runtime.data_pipeline import ingest_and_validate_dataset
            authorization = json.loads(args.authorization.read_text(encoding="utf-8"))
            receipt = ingest_and_validate_dataset(args.workspace, args.source, authorization)
            print("UF F06 DATA PIPELINE: " + receipt["result"] + " | records=" + str(receipt["record_count"]) + " | published=" + str(receipt["dataset_published"]))
            if receipt["result"] not in {"PASS", "REVIEW_REQUIRED", "DUPLICATE_SKIPPED"}:
                return 3
        elif args.command == "train-model":
            sys.path.insert(0, str(ROOT))
            from runtime.model_pipeline import train_linear_regression
            authorization = json.loads(args.authorization.read_text(encoding="utf-8"))
            receipt = train_linear_regression(args.workspace, args.dataset, authorization)
            print("UF F03 MODEL PIPELINE: " + receipt["result"] + " | validation MSE=" + str(receipt["validation_mse"]) + " | model SHA-256=" + receipt["model_sha256"])
        elif args.command == "transform-image":
            sys.path.insert(0, str(ROOT))
            from runtime.media_pipeline import transform_ppm_image
            authorization = json.loads(args.authorization.read_text(encoding="utf-8"))
            receipt = transform_ppm_image(args.workspace, args.image, args.transform, authorization)
            print("UF F14 IMAGE: PASS | " + receipt["artifact"]["path"] + " | SHA-256=" + receipt["artifact"]["sha256"])
        elif args.command == "normalize-audio":
            sys.path.insert(0, str(ROOT))
            from runtime.media_pipeline import normalize_wav_audio
            authorization = json.loads(args.authorization.read_text(encoding="utf-8"))
            receipt = normalize_wav_audio(args.workspace, args.audio, args.target_peak, authorization)
            print("UF F14 AUDIO: PASS | " + receipt["artifact"]["path"] + " | output peak=" + str(receipt["output_peak_normalized"]))
        elif args.command == "run-pipeline":
            sys.path.insert(0, str(ROOT))
            from runtime.orchestrator import run_product_pipeline
            authorization = json.loads(args.authorization.read_text(encoding="utf-8"))
            parameter = float(args.parameter) if args.operation == "NORMALIZE_AUDIO" and args.parameter is not None else args.parameter
            receipt = run_product_pipeline(args.workspace, args.operation, authorization, args.input, parameter, args.timeout)
            print("UF ORCHESTRATED PIPELINE: " + receipt["result"] + " | " + args.operation + " | sealed=" + str(receipt["sealed_artifact_count"]) + " | integrity=" + receipt["workspace_integrity"]["result"])
            if receipt["result"] != "PASS":
                return 3
        elif args.command == "isolated-acceptance":
            sys.path.insert(0, str(ROOT))
            from runtime.isolated_acceptance import run_acceptance_suite
            result = run_acceptance_suite(args.workspace, args.timeout, args.output_limit)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            if result["result"] != "PASS":
                return 3
        elif args.command == "seal-workspace":
            hashes = seal_workspace(args.workspace)
            print(f"UF WORKSPACE SEALED: {len(hashes)} artifacts")
        else:
            report = validate_workspace(args.workspace)
            print(f"UF WORKSPACE VALIDATION: {report['result']} ({len(report['checked_artifacts'])} artifacts)")
            print("Execution: LOCKED | Certification: NOT_CERTIFIED")
        return 0
    except (OSError, json.JSONDecodeError, MissionError, ValueError) as exc:
        print(f"UF FAIL-CLOSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
