"""F12 component integration using dependency, interface and packaging engines."""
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


class IntegrationPipelineError(ValueError):
    """Raised when component integration input or authorization is invalid."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise IntegrationPipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise IntegrationPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise IntegrationPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-integration-", dir=path.parent)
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


def integrate_components(workspace: Path, specification_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Resolve dependencies, verify interface versions and package an integration manifest.

    The integration product is a deterministic ZIP of component descriptors and a resolved
    integration manifest. It does not link arbitrary binaries or deploy executable services.
    """
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise IntegrationPipelineError("F12 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise IntegrationPipelineError("project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F12"] or manifest.get("execution_authorized") is not False):
        raise IntegrationPipelineError("integration pipeline requires an execution-locked F12 workspace")
    mission_id = manifest.get("project_id")
    expected = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "INTEGRATE_COMPONENTS"
            or authorization.get("engine_ids") != ["M03", "M11", "M16"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise IntegrationPipelineError("authorization must bind INTEGRATE_COMPONENTS to M03, M11 and M16")

    source = specification_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise IntegrationPipelineError("integration specification must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 2_000_000:
        raise IntegrationPipelineError("integration specification must contain 1..2 MB")
    try:
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(IntegrationPipelineError(f"non-finite JSON value: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise IntegrationPipelineError("integration specification must be strict UTF-8 JSON") from exc
    if not isinstance(spec, dict) or set(spec) != {"components"}:
        raise IntegrationPipelineError("integration specification must contain only components")
    components = spec.get("components")
    if not isinstance(components, list) or not 1 <= len(components) <= 128:
        raise IntegrationPipelineError("components must contain 1..128 entries")

    normalized = []
    seen = set()
    for index, component in enumerate(components):
        if not isinstance(component, dict) or set(component) - {"id", "depends_on", "provides", "requires"}:
            raise IntegrationPipelineError(f"components[{index}] has an invalid shape")
        component_id = component.get("id")
        if not isinstance(component_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", component_id):
            raise IntegrationPipelineError(f"components[{index}].id must be a safe stable identifier")
        if component_id in seen:
            raise IntegrationPipelineError(f"duplicate component id: {component_id}")
        seen.add(component_id)
        dependencies = component.get("depends_on", [])
        provides = component.get("provides", {})
        requires = component.get("requires", {})
        if not isinstance(dependencies, list) or any(not isinstance(dep, str) or not dep.strip() for dep in dependencies):
            raise IntegrationPipelineError(f"{component_id}.depends_on must be an array of strings")
        if not isinstance(provides, dict) or not isinstance(requires, dict):
            raise IntegrationPipelineError(f"{component_id}.provides/requires must be objects")
        for interfaces in (provides, requires):
            if any(not isinstance(name, str) or not name.strip() or not isinstance(version, str) or not version.strip()
                   for name, version in interfaces.items()):
                raise IntegrationPipelineError(f"{component_id} interface names and versions must be non-empty strings")
        if len(set(dependencies)) != len(dependencies):
            raise IntegrationPipelineError(f"{component_id} contains duplicate dependencies")
        normalized.append({
            "id": component_id,
            "depends_on": dependencies,
            "provides": dict(sorted(provides.items())),
            "requires": dict(sorted(requires.items())),
        })
    if len(normalized) != len(components):
        raise IntegrationPipelineError("component normalization failed")

    from runtime.engine_execution import execute_engine, EngineExecutionError
    engine_auth = {
        "approved": True, "mission_id": mission_id,
        "engine_ids": ["M03", "M11", "M16"],
        "authorization_id": authorization["authorization_id"],
    }
    try:
        dependency_receipt = execute_engine("M03", mission_id, {"operation": "GRAPH_PREFLIGHT_ONLY", "components": normalized}, engine_auth)
        interface_receipt = execute_engine(
            "M11", mission_id,
            {"components": [{"id": item["id"], "provides": item["provides"], "requires": item["requires"]} for item in normalized]},
            engine_auth,
        )
    except EngineExecutionError as exc:
        raise IntegrationPipelineError(f"dependency or interface analysis failed: {exc}") from exc
    dependency = dependency_receipt["result"]["dependency_inventory"]
    interfaces = interface_receipt["result"]
    dependency_order = dependency["topological_order"]
    if dependency_receipt["result"]["resolution_status"] != "GRAPH_VALIDATED_ONLY":
        raise IntegrationPipelineError("M03 did not validate the component dependency graph")

    integration_manifest = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "components": normalized,
        "dependency_order": dependency_order,
        "dependency_graph_sha256": hashlib.sha256(_canonical(dependency)).hexdigest(),
        "interface_checks": interfaces["interface_checks"],
        "interface_status": interfaces["integration_status"],
        "dependency_engine_receipt_sha256": dependency_receipt["receipt_sha256"],
        "interface_engine_receipt_sha256": interface_receipt["receipt_sha256"],
    }
    if interfaces["integration_status"] != "COMPATIBLE":
        receipt = {
            "schema_version": "1.0", "mission_id": mission_id,
            "operation": "F12_COMPONENT_INTEGRATION", "authorization_id": authorization["authorization_id"],
            "result": "FAIL", "component_count": len(normalized),
            "dependency_order": dependency_order, "interface_status": interfaces["integration_status"],
            "interface_checks": interfaces["interface_checks"],
            "dependency_engine_receipt_sha256": dependency_receipt["receipt_sha256"],
            "interface_engine_receipt_sha256": interface_receipt["receipt_sha256"],
            "package_created": False,
            "limitations": ["Interface compatibility is exact-version string matching.", "No binaries are linked, no service is deployed and no runtime interaction is executed."],
        }
        receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
        _atomic_write(root / "evidence" / "integration-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return receipt

    package_files = [
        {"path": "integration-manifest.json", "content_base64": base64.b64encode(json.dumps(integration_manifest, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n").decode("ascii")}
    ]
    for component in sorted(normalized, key=lambda item: item["id"]):
        content = json.dumps(component, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        package_files.append({
            "path": f"components/{component['id']}.json",
            "content_base64": base64.b64encode(content).decode("ascii"),
        })
    try:
        package_receipt = execute_engine("M16", mission_id, {"files": package_files}, engine_auth)
    except EngineExecutionError as exc:
        raise IntegrationPipelineError(f"M16 deterministic integration packaging failed: {exc}") from exc
    try:
        package_bytes = base64.b64decode(package_receipt["result"]["package_base64"], validate=True)
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
            names = archive.namelist()
            expected_names = sorted(item["path"] for item in package_files)
            if sorted(names) != expected_names:
                raise IntegrationPipelineError("M16 package member list does not match requested integration artifacts")
            for item in package_files:
                expected_bytes = base64.b64decode(item["content_base64"], validate=True)
                if archive.read(item["path"]) != expected_bytes:
                    raise IntegrationPipelineError(f"M16 package content verification failed: {item['path']}")
    except (KeyError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, IntegrationPipelineError):
            raise
        raise IntegrationPipelineError("M16 returned an invalid integration package") from exc
    if hashlib.sha256(package_bytes).hexdigest() != package_receipt["result"]["package_sha256"]:
        raise IntegrationPipelineError("M16 package SHA-256 mismatch")

    artifact_path = root / "artifacts" / "integration" / "integration-bundle.zip"
    _atomic_write(artifact_path, package_bytes)
    receipt = {
        "schema_version": "1.0", "mission_id": mission_id,
        "operation": "F12_COMPONENT_INTEGRATION",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "component_count": len(normalized),
        "dependency_order": dependency_order,
        "interface_status": interfaces["integration_status"],
        "interface_checks": interfaces["interface_checks"],
        "dependency_engine_receipt_sha256": dependency_receipt["receipt_sha256"],
        "interface_engine_receipt_sha256": interface_receipt["receipt_sha256"],
        "package_engine_receipt_sha256": package_receipt["receipt_sha256"],
        "package_created": True,
        "artifact": {
            "path": "artifacts/integration/integration-bundle.zip",
            "size_bytes": len(package_bytes),
            "sha256": hashlib.sha256(package_bytes).hexdigest(),
            "members": sorted(item["path"] for item in package_files),
        },
        "limitations": [
            "The integration bundle contains component descriptors and an integration manifest, not linked binaries.",
            "Interface compatibility is exact-version matching; adapters and semantic compatibility are not inferred.",
            "No executable service composition, deployment, runtime integration test or rollback is performed.",
            "This is not independent validation or certification.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "integration-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
