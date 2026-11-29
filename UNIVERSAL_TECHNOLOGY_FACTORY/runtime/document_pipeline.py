"""F10 structured document validation, safe rendering and reproducible packaging."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
import tempfile
import zipfile
import io
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from runtime.engine_execution import execute_engine, EngineExecutionError


class DocumentPipelineError(ValueError):
    """Raised when a documentary product fails structural or evidence checks."""


_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DocumentPipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise DocumentPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise DocumentPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-document-", dir=path.parent)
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


def _render_body_html(body: str) -> str:
    blocks = []
    lines = body.splitlines()
    paragraph = []
    bullets = []

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append("<p>" + html.escape(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def flush_bullets() -> None:
        if bullets:
            blocks.append("<ul>" + "".join("<li>" + html.escape(item) + "</li>" for item in bullets) + "</ul>")
            bullets.clear()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_paragraph()
            flush_bullets()
        elif stripped.startswith("- "):
            flush_paragraph()
            bullets.append(stripped[2:])
        else:
            flush_bullets()
            paragraph.append(stripped)
    flush_paragraph()
    flush_bullets()
    return "\n".join(blocks)


def render_document(workspace: Path, specification_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Validate and render a structured document; verify source references; package all outputs."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise DocumentPipelineError("F10 workspace or regular project manifest is missing")
    try:
        project = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DocumentPipelineError("F10 project manifest is unreadable") from exc
    if (not isinstance(project, dict) or project.get("factory_adapter") != "family-template-v1"
            or project.get("product_families") != ["F10"] or project.get("execution_authorized") is not False):
        raise DocumentPipelineError("document renderer requires an execution-locked F10 workspace")
    mission_id = project.get("project_id")
    expected_auth = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected_auth
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "RENDER_DOCUMENT"
            or authorization.get("engine_ids") != ["M09", "M16"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise DocumentPipelineError("authorization must bind RENDER_DOCUMENT to M09 and M16")

    source = specification_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise DocumentPipelineError("document specification must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 2_000_000:
        raise DocumentPipelineError("document specification must contain 1..2 MB")
    try:
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(DocumentPipelineError(f"non-finite JSON value: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DocumentPipelineError("document specification must be strict UTF-8 JSON") from exc
    if not isinstance(spec, dict) or set(spec) != {"title", "language", "sections", "sources"}:
        raise DocumentPipelineError("document specification must contain exactly title, language, sections and sources")

    schema = {
        "type": "object",
        "required": ["title", "language", "sections", "sources"],
        "additionalProperties": False,
        "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 200},
            "language": {"type": "string", "minLength": 2, "maxLength": 16},
            "sections": {
                "type": "array", "minItems": 1, "maxItems": 100,
                "items": {
                    "type": "object", "required": ["id", "heading", "body", "citations"],
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "string", "minLength": 1, "maxLength": 64},
                        "heading": {"type": "string", "minLength": 1, "maxLength": 200},
                        "body": {"type": "string", "minLength": 1, "maxLength": 20000},
                        "citations": {"type": "array", "maxItems": 100, "items": {"type": "string", "minLength": 1, "maxLength": 64}},
                    },
                },
            },
            "sources": {
                "type": "array", "maxItems": 500,
                "items": {
                    "type": "object", "required": ["id", "title", "uri"],
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "string", "minLength": 1, "maxLength": 64},
                        "title": {"type": "string", "minLength": 1, "maxLength": 500},
                        "uri": {"type": "string", "minLength": 1, "maxLength": 2000},
                    },
                },
            },
        },
    }
    try:
        schema_receipt = execute_engine("M09", mission_id, {"schema": schema, "records": [spec]}, {
            "approved": True, "mission_id": mission_id, "engine_ids": ["M09", "M16"],
            "authorization_id": authorization["authorization_id"],
        })
    except EngineExecutionError as exc:
        raise DocumentPipelineError(f"M09 document schema validation failed: {exc}") from exc
    if schema_receipt["result"]["result"] != "PASS":
        raise DocumentPipelineError("M09 rejected the document structure: " + json.dumps(schema_receipt["result"]["errors"][:20]))

    source_by_id = {}
    for item in spec["sources"]:
        source_id = item["id"]
        if not _ID.fullmatch(source_id) or source_id in source_by_id:
            raise DocumentPipelineError(f"source ID is invalid or duplicated: {source_id}")
        uri = item["uri"]
        parsed = urlparse(uri)
        try:
            _ = parsed.port
        except ValueError as exc:
            raise DocumentPipelineError(f"source {source_id} URI has an invalid port") from exc
        if (parsed.scheme not in {"http", "https"} or not parsed.netloc
                or parsed.username is not None or parsed.password is not None
                or any(ord(character) < 32 or ord(character) == 127 for character in uri)):
            raise DocumentPipelineError(f"source {source_id} URI must be absolute HTTP(S) without embedded credentials or control characters")
        source_by_id[source_id] = item
    section_ids = set()
    referenced = set()
    for section in spec["sections"]:
        if not _ID.fullmatch(section["id"]) or section["id"] in section_ids:
            raise DocumentPipelineError(f"section ID is invalid or duplicated: {section['id']}")
        section_ids.add(section["id"])
        if len(set(section["citations"])) != len(section["citations"]):
            raise DocumentPipelineError(f"section {section['id']} contains duplicate citation IDs")
        missing = sorted(set(section["citations"]) - set(source_by_id))
        if missing:
            raise DocumentPipelineError(f"section {section['id']} references missing source IDs: {missing}")
        referenced.update(section["citations"])

    markdown = [f"# {spec['title']}", "", f"Language: {spec['language']}", ""]
    html_sections = []
    for section in spec["sections"]:
        markdown.extend([f"## {section['heading']}", "", section["body"], ""])
        if section["citations"]:
            markdown.append("Sources: " + ", ".join(f"[{source_id}]" for source_id in section["citations"]))
            markdown.append("")
        html_sections.append(
            "<section id=\"" + html.escape(section["id"], quote=True) + "\">"
            + "<h2>" + html.escape(section["heading"]) + "</h2>"
            + _render_body_html(section["body"])
            + ("<p class=\"citations\">Sources: " + ", ".join(html.escape(source_id) for source_id in section["citations"]) + "</p>" if section["citations"] else "")
            + "</section>"
        )
    markdown.append("## References")
    markdown.append("")
    for source_id in sorted(referenced):
        source_item = source_by_id[source_id]
        markdown.append(f"- [{source_id}] {source_item['title']} — {source_item['uri']}")
    markdown.append("")
    html_references = "".join(
        "<li id=\"ref-" + html.escape(source_id, quote=True) + "\">"
        + html.escape(source_by_id[source_id]["title"])
        + " — <a href=\"" + html.escape(source_by_id[source_id]["uri"], quote=True) + "\">"
        + html.escape(source_by_id[source_id]["uri"]) + "</a></li>"
        for source_id in sorted(referenced)
    )
    html_doc = (
        "<!doctype html><html lang=\"" + html.escape(spec["language"], quote=True) + "\"><head>"
        "<meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>" + html.escape(spec["title"]) + "</title></head><body>"
        "<main><h1>" + html.escape(spec["title"]) + "</h1>"
        + "".join(html_sections)
        + "<section><h2>References</h2><ol>" + html_references + "</ol></section>"
        + "</main></body></html>\n"
    )
    markdown_bytes = "\n".join(markdown).encode("utf-8")
    html_bytes = html_doc.encode("utf-8")
    source_registry = [{"id": source_id, **source_by_id[source_id]} for source_id in sorted(referenced)]
    rendered_manifest = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "title": spec["title"],
        "language": spec["language"],
        "section_count": len(spec["sections"]),
        "referenced_source_count": len(source_registry),
        "unreferenced_source_ids": sorted(set(source_by_id) - referenced),
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "schema_engine_receipt_sha256": schema_receipt["receipt_sha256"],
        "outputs": {
            "document.md": hashlib.sha256(markdown_bytes).hexdigest(),
            "document.html": hashlib.sha256(html_bytes).hexdigest(),
        },
    }
    manifest_bytes = json.dumps(rendered_manifest, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    package_files = [
        {"path": "document.md", "content_base64": base64.b64encode(markdown_bytes).decode("ascii")},
        {"path": "document.html", "content_base64": base64.b64encode(html_bytes).decode("ascii")},
        {"path": "sources.json", "content_base64": base64.b64encode(json.dumps(source_registry, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8") + b"\n").decode("ascii")},
        {"path": "document-manifest.json", "content_base64": base64.b64encode(manifest_bytes).decode("ascii")},
    ]
    try:
        package_receipt = execute_engine("M16", mission_id, {"files": package_files}, {
            "approved": True, "mission_id": mission_id, "engine_ids": ["M09", "M16"],
            "authorization_id": authorization["authorization_id"],
        })
        package_bytes = base64.b64decode(package_receipt["result"]["package_base64"], validate=True)
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
            if sorted(archive.namelist()) != sorted(item["path"] for item in package_files):
                raise DocumentPipelineError("M16 package contents do not match requested document outputs")
            for item in package_files:
                expected_bytes = base64.b64decode(item["content_base64"], validate=True)
                if archive.read(item["path"]) != expected_bytes:
                    raise DocumentPipelineError(f"M16 document package integrity mismatch: {item['path']}")
    except (EngineExecutionError, KeyError, ValueError, TypeError, zipfile.BadZipFile) as exc:
        if isinstance(exc, DocumentPipelineError):
            raise
        raise DocumentPipelineError(f"M16 document package generation failed: {exc}") from exc
    if hashlib.sha256(package_bytes).hexdigest() != package_receipt["result"]["package_sha256"]:
        raise DocumentPipelineError("M16 package hash mismatch")

    outputs = {
        "document.md": markdown_bytes,
        "document.html": html_bytes,
        "document-manifest.json": manifest_bytes,
        "document-package.zip": package_bytes,
    }
    output_hashes = {}
    for name, data_bytes in outputs.items():
        relative = "artifacts/document/" + name
        _atomic_write(root / relative, data_bytes)
        output_hashes[name] = {"path": relative, "size_bytes": len(data_bytes), "sha256": hashlib.sha256(data_bytes).hexdigest()}

    receipt = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F10_DOCUMENT_RENDER_AND_PACKAGE",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "section_count": len(spec["sections"]),
        "source_count": len(source_registry),
        "unreferenced_source_count": len(rendered_manifest["unreferenced_source_ids"]),
        "schema_engine_receipt_sha256": schema_receipt["receipt_sha256"],
        "package_engine_receipt_sha256": package_receipt["receipt_sha256"],
        "outputs": output_hashes,
        "artifact": output_hashes["document-package.zip"],
        "limitations": [
            "The renderer supports structured plain text and simple hyphen bullet lists, not full CommonMark or DOCX/PDF layout.",
            "Source references are checked structurally; source content is not fetched or independently verified.",
            "HTML output escapes body/title/heading/source text and does not accept raw HTML.",
            "This operation does not certify factual accuracy, authorship, legal compliance or accessibility.",
        ],
    }
    receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
    _atomic_write(root / "evidence" / "document-render-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return receipt
