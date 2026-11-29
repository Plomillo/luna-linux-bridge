"""F13 hardware bill-of-materials validation and reproducible manufacturing package."""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import tempfile
import zipfile
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class HardwarePipelineError(ValueError):
    """Raised when a hardware BOM fails structural, cost or integration gates."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise HardwarePipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _safe_csv(value: str) -> str:
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise HardwarePipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise HardwarePipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-hardware-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def create_hardware_bom(workspace: Path, specification_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Validate quantities, costs, dependency/interface graph and emit a deterministic BOM package."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise HardwarePipelineError("F13 workspace or regular project manifest is missing")
    try:
        project = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise HardwarePipelineError("F13 project manifest is unreadable") from exc
    if (not isinstance(project, dict) or project.get("factory_adapter") != "family-template-v1"
            or project.get("product_families") != ["F13"] or project.get("execution_authorized") is not False):
        raise HardwarePipelineError("hardware BOM requires an execution-locked F13 workspace")
    mission_id = project.get("project_id")
    required_engines = ["M03", "M11", "M15", "M16"]
    expected_auth = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected_auth
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "CREATE_HARDWARE_BOM"
            or authorization.get("engine_ids") != required_engines
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise HardwarePipelineError("authorization must bind CREATE_HARDWARE_BOM to M03, M11, M15 and M16")

    source = specification_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise HardwarePipelineError("BOM specification must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 2_000_000:
        raise HardwarePipelineError("BOM specification must contain 1..2 MB")
    try:
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(HardwarePipelineError(f"non-finite JSON value: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise HardwarePipelineError("BOM specification must be strict UTF-8 JSON") from exc
    if not isinstance(spec, dict) or set(spec) != {"product", "budget_usd", "components"}:
        raise HardwarePipelineError("BOM specification must contain product, budget_usd and components")
    product = spec["product"]
    if (not isinstance(product, dict) or set(product) != {"name", "revision"}
            or not isinstance(product["name"], str) or not product["name"].strip() or len(product["name"]) > 200
            or not isinstance(product["revision"], str) or not product["revision"].strip() or len(product["revision"]) > 64):
        raise HardwarePipelineError("product must define non-empty name and revision")
    try:
        budget = Decimal(str(spec["budget_usd"]))
    except (InvalidOperation, ValueError) as exc:
        raise HardwarePipelineError("budget_usd must be a decimal number") from exc
    if not budget.is_finite() or budget <= 0 or budget > Decimal("1000000000"):
        raise HardwarePipelineError("budget_usd must be finite and within the positive safety bound")
    components = spec["components"]
    if not isinstance(components, list) or not 1 <= len(components) <= 256:
        raise HardwarePipelineError("components must contain 1..256 line items")

    normalized = []
    seen = set()
    for index, item in enumerate(components):
        allowed = {"reference", "part_number", "manufacturer", "description", "quantity", "unit_cost_usd",
                   "lead_time_days", "depends_on", "provides", "requires"}
        if not isinstance(item, dict) or set(item) != allowed:
            raise HardwarePipelineError(f"components[{index}] must contain exactly {sorted(allowed)}")
        reference = item["reference"]
        if not isinstance(reference, str) or not reference or len(reference) > 32 or not all(ch.isalnum() or ch in "._-" for ch in reference):
            raise HardwarePipelineError(f"components[{index}].reference is invalid")
        if reference in seen:
            raise HardwarePipelineError(f"duplicate BOM reference: {reference}")
        seen.add(reference)
        for name, value, maxlen in (("part_number", item["part_number"], 128), ("manufacturer", item["manufacturer"], 200), ("description", item["description"], 1000)):
            if not isinstance(value, str) or not value.strip() or len(value) > maxlen:
                raise HardwarePipelineError(f"{reference}.{name} must be non-empty text up to {maxlen} characters")
        quantity = item["quantity"]
        lead = item["lead_time_days"]
        if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= 1_000_000:
            raise HardwarePipelineError(f"{reference}.quantity must be an integer from 1 to 1000000")
        if isinstance(lead, bool) or not isinstance(lead, int) or not 0 <= lead <= 3650:
            raise HardwarePipelineError(f"{reference}.lead_time_days must be an integer from 0 to 3650")
        try:
            unit_cost = Decimal(str(item["unit_cost_usd"]))
        except (InvalidOperation, ValueError) as exc:
            raise HardwarePipelineError(f"{reference}.unit_cost_usd must be a decimal number") from exc
        if not unit_cost.is_finite() or unit_cost < 0 or unit_cost > Decimal("100000000"):
            raise HardwarePipelineError(f"{reference}.unit_cost_usd is outside the supported range")
        unit_cost = unit_cost.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        dependencies = item["depends_on"]
        provides, requires = item["provides"], item["requires"]
        if not isinstance(dependencies, list) or any(not isinstance(dep, str) or not dep for dep in dependencies):
            raise HardwarePipelineError(f"{reference}.depends_on must be an array of references")
        if len(set(dependencies)) != len(dependencies):
            raise HardwarePipelineError(f"{reference} has duplicate dependencies")
        if not isinstance(provides, dict) or not isinstance(requires, dict):
            raise HardwarePipelineError(f"{reference}.provides/requires must be objects")
        if any(not isinstance(k, str) or not k or not isinstance(v, str) or not v for k, v in {**provides, **requires}.items()):
            raise HardwarePipelineError(f"{reference} interface name/version entries are invalid")
        line_total = (unit_cost * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        normalized.append({
            "reference": reference, "part_number": item["part_number"].strip(),
            "manufacturer": item["manufacturer"].strip(), "description": item["description"].strip(),
            "quantity": quantity, "unit_cost_usd": str(unit_cost),
            "line_total_usd": str(line_total), "lead_time_days": lead,
            "depends_on": dependencies,
            "provides": dict(sorted(provides.items())), "requires": dict(sorted(requires.items())),
        })
    total_cost = sum((Decimal(item["line_total_usd"]) for item in normalized), Decimal("0.00")).quantize(Decimal("0.01"))
    if total_cost > budget:
        raise HardwarePipelineError("BOM total $" + str(total_cost) + " exceeds budget $" + str(budget))

    engine_auth = {
        "approved": True, "mission_id": mission_id,
        "engine_ids": required_engines, "authorization_id": authorization["authorization_id"],
    }
    try:
        dependency_receipt = execute_engine("M03", mission_id, {
            "components": [
                {"id": item["reference"], "depends_on": item["depends_on"],
                 "provides": item["provides"], "requires": item["requires"]}
                for item in normalized
            ]
        }, engine_auth)
        interface_receipt = execute_engine("M11", mission_id, {
            "components": [
                {"id": item["reference"], "provides": item["provides"], "requires": item["requires"]}
                for item in normalized
            ]
        }, engine_auth)
        threat_receipt = execute_engine("M15", mission_id, {
            "assets": [f"third-party supply item {item['manufacturer']} {item['part_number']}" for item in normalized],
            "trust_boundaries": ["supplier provenance", "part authenticity", "physical safety and electrical compatibility"],
        }, engine_auth)
    except EngineExecutionError as exc:
        raise HardwarePipelineError(f"F13 BOM analysis engine failed: {exc}") from exc
    order = dependency_receipt["result"]["dependency_inventory"]["topological_order"]
    compatibility = interface_receipt["result"]
    if compatibility["integration_status"] != "COMPATIBLE":
        receipt = {
            "schema_version": "1.0", "mission_id": mission_id,
            "operation": "F13_HARDWARE_BOM", "authorization_id": authorization["authorization_id"],
            "result": "FAIL", "component_count": len(normalized),
            "interface_status": compatibility["integration_status"],
            "interface_checks": compatibility["interface_checks"],
            "total_cost_usd": str(total_cost), "budget_usd": str(budget),
            "package_created": False,
            "limitations": ["BOM package was not published because interface requirements are unsatisfied."],
        }
        receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
        _atomic_write(root / "evidence" / "hardware-bom-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return receipt

    by_ref = {item["reference"]: item for item in normalized}
    bom_csv_buffer = io.StringIO(newline="")
    writer = csv.writer(bom_csv_buffer, lineterminator="\n")
    writer.writerow(["Reference", "Part Number", "Manufacturer", "Description", "Quantity", "Unit Cost USD", "Line Total USD", "Lead Time Days", "Dependencies"])
    for reference in order:
        item = by_ref[reference]
        writer.writerow([
            _safe_csv(item["reference"]), _safe_csv(item["part_number"]), _safe_csv(item["manufacturer"]),
            _safe_csv(item["description"]), item["quantity"], item["unit_cost_usd"], item["line_total_usd"],
            item["lead_time_days"], ";".join(item["depends_on"]),
        ])
    csv_bytes = bom_csv_buffer.getvalue().encode("utf-8")
    bom = {
        "schema_version": "1.0", "mission_id": mission_id,
        "product": product, "currency": "USD",
        "components": sorted(normalized, key=lambda item: item["reference"]),
        "assembly_order": order,
        "total_component_count": len(normalized),
        "total_quantity": sum(item["quantity"] for item in normalized),
        "total_cost_usd": str(total_cost),
        "budget_usd": str(budget),
        "budget_remaining_usd": str((budget - total_cost).quantize(Decimal("0.01"))),
        "interface_checks": compatibility["interface_checks"],
        "engine_receipts": {
            "M03": dependency_receipt["receipt_sha256"],
            "M11": interface_receipt["receipt_sha256"],
            "M15": threat_receipt["receipt_sha256"],
        },
    }
    bom_bytes = json.dumps(bom, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    screen_bytes = json.dumps(threat_receipt["result"], sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    package_files = [
        {"path": "bom.csv", "content_base64": base64.b64encode(csv_bytes).decode("ascii")},
        {"path": "bom.json", "content_base64": base64.b64encode(bom_bytes).decode("ascii")},
        {"path": "supply-chain-screen.json", "content_base64": base64.b64encode(screen_bytes).decode("ascii")},
    ]
    try:
        package_receipt = execute_engine("M16", mission_id, {"files": package_files}, engine_auth)
        package_bytes = base64.b64decode(package_receipt["result"]["package_base64"], validate=True)
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
            if sorted(archive.namelist()) != sorted(item["path"] for item in package_files):
                raise HardwarePipelineError("M16 BOM package member list mismatch")
            for item in package_files:
                if archive.read(item["path"]) != base64.b64decode(item["content_base64"], validate=True):
                    raise HardwarePipelineError(f"M16 BOM package content mismatch: {item['path']}")
    except (EngineExecutionError, KeyError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, HardwarePipelineError):
            raise
        raise HardwarePipelineError(f"M16 BOM packaging failed: {exc}") from exc
    if hashlib.sha256(package_bytes).hexdigest() != package_receipt["result"]["package_sha256"]:
        raise HardwarePipelineError("M16 BOM package hash mismatch")

    outputs = {
        "bom.csv": csv_bytes, "bom.json": bom_bytes, "supply-chain-screen.json": screen_bytes,
        "bom-package.zip": package_bytes,
    }
    output_records = {}
    for name, data_bytes in outputs.items():
        relative = "artifacts/hardware/" + name
        _atomic_write(root / relative, data_bytes)
        output_records[name] = {"path": relative, "size_bytes": len(data_bytes), "sha256": hashlib.sha256(data_bytes).hexdigest()}
    receipt = {
        "schema_version": "1.0", "mission_id": mission_id,
        "operation": "F13_HARDWARE_BOM",
        "authorization_id": authorization["authorization_id"],
        "result": "REVIEW_REQUIRED" if threat_receipt["result"]["security_review_required"] else "PASS",
        "component_count": len(normalized),
        "assembly_order": order,
        "total_quantity": bom["total_quantity"],
        "total_cost_usd": str(total_cost),
        "budget_usd": str(budget),
        "budget_remaining_usd": bom["budget_remaining_usd"],
        "interface_status": compatibility["integration_status"],
        "supply_chain_candidate_threats": threat_receipt["result"]["candidate_threat_count"],
        "engine_receipts": {
            "M03": dependency_receipt["receipt_sha256"],
            "M11": interface_receipt["receipt_sha256"],
            "M15": threat_receipt["receipt_sha256"],
            "M16": package_receipt["receipt_sha256"],
        },
        "outputs": output_records,
        "artifact": output_records["bom-package.zip"],
        "physical_manufacturing_performed": False,
        "limitations": [
            "Costs are user-supplied USD estimates; no supplier prices, stock or lead times are retrieved.",
            "The BOM is not an electrical, mechanical, thermal, regulatory or safety design validation.",
            "No purchasing order, fabrication, assembly, test bench or certification is performed.",
            "Third-party supply chain screening is heuristic and requires human review.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "hardware-bom-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
