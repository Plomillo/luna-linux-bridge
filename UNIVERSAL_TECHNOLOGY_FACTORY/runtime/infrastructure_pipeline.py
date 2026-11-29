"""F08 pinned container topology generation and resource/contract verification."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class InfrastructurePipelineError(ValueError):
    """Raised when an infrastructure plan violates a declared gate."""


_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}\Z")
_IMAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:+-]*@sha256:[0-9a-f]{64}\Z")
_PORT = re.compile(r"(?:(?:127\.0\.0\.1|0\.0\.0\.0):)?([0-9]{1,5}):([0-9]{1,5})(?:/(tcp|udp))?\Z")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InfrastructurePipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise InfrastructurePipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise InfrastructurePipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-infra-", dir=path.parent)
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


def build_container_topology(workspace: Path, specification_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Create digest-pinned Compose topology and resource plan; do not provision infrastructure."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise InfrastructurePipelineError("F08 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InfrastructurePipelineError("F08 project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F08"] or manifest.get("execution_authorized") is not False):
        raise InfrastructurePipelineError("infrastructure pipeline requires an execution-locked F08 workspace")
    mission_id = manifest.get("project_id")
    expected = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    required_engines = ["M03", "M11", "M15", "M16"]
    if (not isinstance(authorization, dict) or set(authorization) != expected
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "BUILD_CONTAINER_TOPOLOGY"
            or authorization.get("engine_ids") != required_engines
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise InfrastructurePipelineError("authorization must bind BUILD_CONTAINER_TOPOLOGY to M03, M11, M15 and M16")

    source = specification_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise InfrastructurePipelineError("topology specification must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 1_000_000:
        raise InfrastructurePipelineError("topology specification must contain 1..1 MB")
    try:
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(InfrastructurePipelineError(f"non-finite JSON value: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise InfrastructurePipelineError("topology specification must be strict UTF-8 JSON") from exc
    if not isinstance(spec, dict) or set(spec) != {"services", "budgets"}:
        raise InfrastructurePipelineError("topology specification must contain only services and budgets")
    services, budgets = spec["services"], spec["budgets"]
    if not isinstance(services, list) or not 1 <= len(services) <= 64:
        raise InfrastructurePipelineError("services must contain 1..64 entries")
    if not isinstance(budgets, dict) or set(budgets) != {"cpu_millicores", "memory_mb"}:
        raise InfrastructurePipelineError("budgets must define cpu_millicores and memory_mb")
    for key, value in budgets.items():
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise InfrastructurePipelineError(f"budget {key} must be a positive integer")
    if budgets["cpu_millicores"] > 256_000 or budgets["memory_mb"] > 1_048_576:
        raise InfrastructurePipelineError("declared resource budget exceeds UF safety bounds")

    normalized = []
    seen = set()
    used_ports = set()
    for index, service in enumerate(services):
        allowed = {"id", "image", "depends_on", "ports", "cpu_millicores", "memory_mb", "provides", "requires"}
        if not isinstance(service, dict) or set(service) != allowed:
            raise InfrastructurePipelineError(f"services[{index}] must contain exactly {sorted(allowed)}")
        service_id = service["id"]
        if not isinstance(service_id, str) or not _ID.fullmatch(service_id) or service_id in seen:
            raise InfrastructurePipelineError(f"services[{index}].id must be unique and safe")
        seen.add(service_id)
        image = service["image"]
        if not isinstance(image, str) or not _IMAGE.fullmatch(image):
            raise InfrastructurePipelineError(f"service {service_id} image must be pinned by sha256 digest")
        deps = service["depends_on"]
        ports = service["ports"]
        cpu, memory = service["cpu_millicores"], service["memory_mb"]
        provides, requires = service["provides"], service["requires"]
        if not isinstance(deps, list) or any(not isinstance(dep, str) or not _ID.fullmatch(dep) for dep in deps):
            raise InfrastructurePipelineError(f"service {service_id} depends_on must contain safe service IDs")
        if len(set(deps)) != len(deps):
            raise InfrastructurePipelineError(f"service {service_id} has duplicate dependencies")
        if not isinstance(ports, list) or len(ports) > 32 or any(not isinstance(port, str) for port in ports):
            raise InfrastructurePipelineError(f"service {service_id} ports must be an array of at most 32 mappings")
        for port in ports:
            match = _PORT.fullmatch(port)
            if not match:
                raise InfrastructurePipelineError(f"service {service_id} has an invalid port mapping: {port}")
            host_port, container_port = int(match.group(1)), int(match.group(2))
            if not 1 <= host_port <= 65535 or not 1 <= container_port <= 65535:
                raise InfrastructurePipelineError(f"service {service_id} has an out-of-range port")
            protocol = match.group(3) or "tcp"
            key = (host_port, protocol)
            if key in used_ports:
                raise InfrastructurePipelineError(f"host port {host_port}/{protocol} is assigned more than once")
            used_ports.add(key)
        for label, amount, maximum in (("cpu_millicores", cpu, 256_000), ("memory_mb", memory, 1_048_576)):
            if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= maximum:
                raise InfrastructurePipelineError(f"service {service_id} {label} must be a positive bounded integer")
        if not isinstance(provides, dict) or not isinstance(requires, dict):
            raise InfrastructurePipelineError(f"service {service_id} provides/requires must be objects")
        if any(not isinstance(name, str) or not name or not isinstance(version, str) or not version for name, version in {**provides, **requires}.items()):
            raise InfrastructurePipelineError(f"service {service_id} interface names/versions are invalid")
        normalized.append({
            "id": service_id, "image": image, "depends_on": deps, "ports": ports,
            "cpu_millicores": cpu, "memory_mb": memory,
            "provides": dict(sorted(provides.items())), "requires": dict(sorted(requires.items())),
        })
    total_cpu = sum(item["cpu_millicores"] for item in normalized)
    total_memory = sum(item["memory_mb"] for item in normalized)
    if total_cpu > budgets["cpu_millicores"] or total_memory > budgets["memory_mb"]:
        raise InfrastructurePipelineError("declared services exceed aggregate CPU or memory budget")

    engine_auth = {
        "approved": True, "mission_id": mission_id, "engine_ids": required_engines,
        "authorization_id": authorization["authorization_id"],
    }
    try:
        dependency_receipt = execute_engine("M03", mission_id, {
            "components": [
                {"id": item["id"], "depends_on": item["depends_on"], "provides": item["provides"], "requires": item["requires"]}
                for item in normalized
            ]
        }, engine_auth)
        interface_receipt = execute_engine("M11", mission_id, {
            "components": [
                {"id": item["id"], "provides": item["provides"], "requires": item["requires"]}
                for item in normalized
            ]
        }, engine_auth)
        threat_receipt = execute_engine("M15", mission_id, {
            "assets": [{"service": item["id"], "image": item["image"]} for item in normalized],
            "trust_boundaries": ["host-to-container port exposure", "container network", "image supply chain", "resource boundary"],
        }, engine_auth)
    except EngineExecutionError as exc:
        raise InfrastructurePipelineError(f"F08 topology engine validation failed: {exc}") from exc
    dependency = dependency_receipt["result"]["dependency_inventory"]
    compatibility = interface_receipt["result"]
    if compatibility["integration_status"] != "COMPATIBLE":
        receipt = {
            "schema_version": "1.0", "mission_id": mission_id,
            "operation": "F08_CONTAINER_TOPOLOGY", "authorization_id": authorization["authorization_id"],
            "result": "FAIL", "dependency_order": dependency["topological_order"],
            "interface_status": compatibility["integration_status"],
            "interface_checks": compatibility["interface_checks"],
            "resource_totals": {"cpu_millicores": total_cpu, "memory_mb": total_memory},
            "package_created": False,
            "limitations": ["Container topology was not published because interface contracts are unsatisfied."],
        }
        receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
        _atomic_write(root / "evidence" / "infrastructure-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return receipt

    by_id = {item["id"]: item for item in normalized}
    compose = ["services:"]
    for service_id in dependency["topological_order"]:
        item = by_id[service_id]
        compose.extend([f"  {service_id}:", f"    image: {json.dumps(item['image'])}"])
        compose.append("    restart: unless-stopped")
        if item["depends_on"]:
            compose.append("    depends_on:")
            for dep in sorted(item["depends_on"]):
                compose.append(f"      - {json.dumps(dep)}")
        if item["ports"]:
            compose.append("    ports:")
            for port in item["ports"]:
                compose.append(f"      - {json.dumps(port)}")
        cpu_limit = f"{item['cpu_millicores'] / 1000:.3f}".rstrip("0").rstrip(".")
        compose.extend([
            "    deploy:",
            "      resources:",
            "        limits:",
            "          cpus: " + json.dumps(cpu_limit),
            "          memory: " + json.dumps(str(item["memory_mb"]) + "M"),
        ])
    compose_bytes = ("\n".join(compose) + "\n").encode("utf-8")
    topology = {
        "schema_version": "1.0", "mission_id": mission_id,
        "services": normalized, "dependency_order": dependency["topological_order"],
        "interfaces": compatibility["interface_checks"],
        "resource_totals": {"cpu_millicores": total_cpu, "memory_mb": total_memory},
        "resource_budgets": budgets,
        "engine_receipts": {
            "M03": dependency_receipt["receipt_sha256"],
            "M11": interface_receipt["receipt_sha256"],
            "M15": threat_receipt["receipt_sha256"],
        },
    }
    topology_bytes = json.dumps(topology, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    threat_bytes = json.dumps(threat_receipt["result"], sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    files = [
        {"path": "compose.yaml", "content_base64": base64.b64encode(compose_bytes).decode("ascii")},
        {"path": "topology.json", "content_base64": base64.b64encode(topology_bytes).decode("ascii")},
        {"path": "threat-screen.json", "content_base64": base64.b64encode(threat_bytes).decode("ascii")},
    ]
    try:
        package_receipt = execute_engine("M16", mission_id, {"files": files}, engine_auth)
        package_bytes = base64.b64decode(package_receipt["result"]["package_base64"], validate=True)
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
            if sorted(archive.namelist()) != sorted(item["path"] for item in files):
                raise InfrastructurePipelineError("M16 package file list mismatch")
            for item in files:
                if archive.read(item["path"]) != base64.b64decode(item["content_base64"], validate=True):
                    raise InfrastructurePipelineError(f"M16 package verification failed: {item['path']}")
    except (EngineExecutionError, KeyError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, InfrastructurePipelineError):
            raise
        raise InfrastructurePipelineError(f"M16 topology packaging failed: {exc}") from exc
    if hashlib.sha256(package_bytes).hexdigest() != package_receipt["result"]["package_sha256"]:
        raise InfrastructurePipelineError("M16 package hash mismatch")

    outputs = {
        "compose.yaml": compose_bytes,
        "topology.json": topology_bytes,
        "threat-screen.json": threat_bytes,
        "infrastructure-package.zip": package_bytes,
    }
    output_hashes = {}
    for name, data_bytes in outputs.items():
        relative = "artifacts/infrastructure/" + name
        _atomic_write(root / relative, data_bytes)
        output_hashes[name] = {"path": relative, "size_bytes": len(data_bytes), "sha256": hashlib.sha256(data_bytes).hexdigest()}
    result = "REVIEW_REQUIRED" if threat_receipt["result"]["security_review_required"] else "PASS"
    receipt = {
        "schema_version": "1.0", "mission_id": mission_id,
        "operation": "F08_CONTAINER_TOPOLOGY",
        "authorization_id": authorization["authorization_id"],
        "result": result,
        "dependency_order": dependency["topological_order"],
        "interface_status": compatibility["integration_status"],
        "resource_totals": {"cpu_millicores": total_cpu, "memory_mb": total_memory},
        "resource_budgets": budgets,
        "threat_candidate_count": threat_receipt["result"]["candidate_threat_count"],
        "engine_receipts": {
            "M03": dependency_receipt["receipt_sha256"],
            "M11": interface_receipt["receipt_sha256"],
            "M15": threat_receipt["receipt_sha256"],
            "M16": package_receipt["receipt_sha256"],
        },
        "outputs": output_hashes,
        "artifact": output_hashes["infrastructure-package.zip"],
        "deployment_performed": False,
        "limitations": [
            "Images must be pinned by sha256 digest; images are not pulled or verified against a registry.",
            "Only service dependencies, ports, CPU/memory limits and exact interface-version contracts are rendered.",
            "No container runtime, orchestrator, cluster, cloud account or infrastructure is contacted or provisioned.",
            "M15 output is heuristic; security review and image provenance checks remain required.",
            "This is not independent infrastructure validation or certification.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "infrastructure-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
