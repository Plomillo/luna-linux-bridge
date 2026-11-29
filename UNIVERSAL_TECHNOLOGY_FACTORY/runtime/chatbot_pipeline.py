"""F05 deterministic intent/slot chatbot runtime with a default-deny internal response tool."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

from runtime.engine_execution import execute_engine, EngineExecutionError


class ChatbotPipelineError(ValueError):
    """Raised when chatbot configuration, messages or authorization are invalid."""


_TOOL_ID = "chat.respond"
_SLOT = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    cursor = path.parent
    while cursor != cursor.parent:
        if cursor.exists() and cursor.is_symlink():
            raise ChatbotPipelineError(f"refusing symlinked output directory: {cursor}")
        if (cursor / "project.manifest.json").is_file():
            break
        cursor = cursor.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ChatbotPipelineError(f"refusing to replace symbolic link: {path}")
    fd, temporary = tempfile.mkstemp(prefix=".uf-chatbot-", dir=path.parent)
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


def _normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _phrase_matches(message: str, phrase: str) -> bool:
    normalized = _normalize(phrase)
    if not normalized:
        return False
    return re.search(r"(?<!\w)" + re.escape(normalized) + r"(?!\w)", message) is not None


def _match_intent(message: str, intents: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str]:
    normalized = _normalize(message)
    matches: list[tuple[int, dict[str, Any]]] = []
    for intent in intents:
        lengths = [len(_normalize(phrase)) for phrase in intent["phrases"] if _phrase_matches(normalized, phrase)]
        if lengths:
            matches.append((max(lengths), intent))
    if not matches:
        return None, "NO_MATCH"
    longest = max(length for length, _ in matches)
    best = [intent for length, intent in matches if length == longest]
    if len(best) != 1:
        return None, "AMBIGUOUS"
    return best[0], "MATCH"


def run_chat_session(workspace: Path, conversation_path: Path, authorization: dict[str, Any]) -> dict[str, Any]:
    """Run bounded exact-phrase intent matching and explicit slot collection."""
    root = workspace.expanduser().resolve()
    manifest_path = root / "project.manifest.json"
    if not root.is_dir() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise ChatbotPipelineError("F05 workspace or regular project manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ChatbotPipelineError("F05 project manifest is unreadable") from exc
    if (not isinstance(manifest, dict) or manifest.get("factory_adapter") != "family-template-v1"
            or manifest.get("product_families") != ["F05"] or manifest.get("execution_authorized") is not False):
        raise ChatbotPipelineError("chatbot runtime requires an execution-locked F05 workspace")
    mission_id = manifest.get("project_id")

    source = conversation_path.expanduser()
    if source.is_symlink() or not source.is_file():
        raise ChatbotPipelineError("conversation input must be a regular non-symlink file")
    raw = source.read_bytes()
    if not raw or len(raw) > 1_000_000:
        raise ChatbotPipelineError("conversation input must contain 1..1,000,000 bytes")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(ChatbotPipelineError(f"non-finite JSON value: {value}")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ChatbotPipelineError("conversation input must be strict UTF-8 JSON") from exc
    if not isinstance(data, dict) or set(data) != {"bot", "messages"}:
        raise ChatbotPipelineError("conversation input must contain exactly bot and messages")
    bot, messages = data["bot"], data["messages"]
    if not isinstance(bot, dict) or set(bot) != {"fallback_response", "tool_allowlist", "denied_tools", "intents"}:
        raise ChatbotPipelineError("bot config must contain fallback_response, tool_allowlist, denied_tools and intents")
    if not isinstance(bot["fallback_response"], str) or not bot["fallback_response"].strip() or len(bot["fallback_response"]) > 2000:
        raise ChatbotPipelineError("fallback_response must be non-empty text up to 2000 characters")
    for label in ("tool_allowlist", "denied_tools"):
        value = bot[label]
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value) or len(set(value)) != len(value):
            raise ChatbotPipelineError(f"{label} must be a unique array of tool names")
        if any(item != _TOOL_ID for item in value):
            raise ChatbotPipelineError(f"{label} contains an unregistered tool")
    intents = bot["intents"]
    if not isinstance(intents, list) or not 1 <= len(intents) <= 128:
        raise ChatbotPipelineError("intents must contain 1..128 entries")
    seen_intents = set()
    seen_phrases = set()
    normalized_intents = []
    for index, intent in enumerate(intents):
        if not isinstance(intent, dict) or set(intent) - {"id", "phrases", "response", "required_slots", "slot_prompts"}:
            raise ChatbotPipelineError(f"intents[{index}] has an invalid shape")
        intent_id = intent.get("id")
        phrases = intent.get("phrases")
        response = intent.get("response")
        required_slots = intent.get("required_slots", [])
        prompts = intent.get("slot_prompts", {})
        if not isinstance(intent_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", intent_id) or intent_id in seen_intents:
            raise ChatbotPipelineError(f"intents[{index}].id must be unique and safe")
        if not isinstance(phrases, list) or not phrases or any(not isinstance(p, str) or not p.strip() or len(p) > 160 for p in phrases):
            raise ChatbotPipelineError(f"intent {intent_id} phrases must be non-empty bounded strings")
        if not isinstance(response, str) or not response.strip() or len(response) > 2000:
            raise ChatbotPipelineError(f"intent {intent_id} response must be non-empty text up to 2000 characters")
        if not isinstance(required_slots, list) or any(not isinstance(slot, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", slot) for slot in required_slots):
            raise ChatbotPipelineError(f"intent {intent_id} required_slots is invalid")
        if len(set(required_slots)) != len(required_slots) or not isinstance(prompts, dict):
            raise ChatbotPipelineError(f"intent {intent_id} required_slots/slot_prompts are malformed")
        if set(prompts) != set(required_slots) or any(not isinstance(value, str) or not value.strip() or len(value) > 500 for value in prompts.values()):
            raise ChatbotPipelineError(f"intent {intent_id} must provide one prompt per required slot")
        placeholders = set(_SLOT.findall(response))
        if placeholders != set(required_slots):
            raise ChatbotPipelineError(f"intent {intent_id} response placeholders must exactly match required_slots")
        for phrase in phrases:
            normalized_phrase = _normalize(phrase)
            if normalized_phrase in seen_phrases:
                raise ChatbotPipelineError(f"duplicate normalized phrase: {phrase}")
            seen_phrases.add(normalized_phrase)
        seen_intents.add(intent_id)
        normalized_intents.append({
            "id": intent_id,
            "phrases": phrases,
            "response": response,
            "required_slots": required_slots,
            "slot_prompts": prompts,
        })
    if not isinstance(messages, list) or not 1 <= len(messages) <= 100:
        raise ChatbotPipelineError("messages must contain 1..100 entries")

    expected_auth = {"approved", "mission_id", "operation", "engine_ids", "authorization_id"}
    if (not isinstance(authorization, dict) or set(authorization) != expected_auth
            or authorization.get("approved") is not True
            or authorization.get("mission_id") != mission_id
            or authorization.get("operation") != "RUN_CHAT_SESSION"
            or authorization.get("engine_ids") != ["M07"]
            or not isinstance(authorization.get("authorization_id"), str)
            or not authorization["authorization_id"].strip()
            or len(authorization["authorization_id"]) > 128):
        raise ChatbotPipelineError("authorization must bind RUN_CHAT_SESSION to M07")

    try:
        policy_receipt = execute_engine("M07", mission_id, {
            "requested_tools": [_TOOL_ID],
            "allowlist": bot["tool_allowlist"],
            "denied_tools": bot["denied_tools"],
        }, {
            "approved": True, "mission_id": mission_id,
            "engine_ids": ["M07"], "authorization_id": authorization["authorization_id"],
        })
    except EngineExecutionError as exc:
        raise ChatbotPipelineError(f"M07 chatbot policy evaluation failed: {exc}") from exc
    policy = policy_receipt["result"]
    if policy["denied_count"]:
        receipt = {
            "schema_version": "1.0", "mission_id": mission_id,
            "operation": "F05_CHAT_SESSION", "authorization_id": authorization["authorization_id"],
            "result": "BLOCKED", "policy_decisions": policy["decisions"],
            "policy_engine_receipt_sha256": policy_receipt["receipt_sha256"],
            "messages_processed": 0, "tool_invocations": 0,
            "limitations": ["M07 denied chat.respond; no conversation messages were processed."],
        }
        receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
        _atomic_write(root / "evidence" / "chat-session-receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
        return receipt

    state: dict[str, Any] = {}
    transcript = []
    for index, message in enumerate(messages):
        if not isinstance(message, dict) or set(message) - {"text", "slots"}:
            raise ChatbotPipelineError(f"messages[{index}] has an invalid shape")
        text = message.get("text")
        slots = message.get("slots", {})
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise ChatbotPipelineError(f"messages[{index}].text must be non-empty text up to 2000 characters")
        if not isinstance(slots, dict) or any(not isinstance(key, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", key)
                                               or not isinstance(value, (str, int, float, bool)) for key, value in slots.items()):
            raise ChatbotPipelineError(f"messages[{index}].slots must map safe slot names to scalar values")
        state.update(slots)
        intent, status = _match_intent(text, normalized_intents)
        if intent is None:
            response = bot["fallback_response"] if status == "NO_MATCH" else "Your request matches multiple intents; please clarify."
            transcript.append({"turn": index + 1, "user": text, "intent_status": status, "response": response})
            continue
        missing = [slot for slot in intent["required_slots"] if slot not in state or state[slot] == ""]
        if missing:
            response = intent["slot_prompts"][missing[0]]
            transcript.append({"turn": index + 1, "user": text, "intent_id": intent["id"], "intent_status": "SLOT_REQUIRED", "missing_slots": missing, "response": response})
        else:
            response = intent["response"]
            for slot in intent["required_slots"]:
                replacement = str(state[slot])
                response = response.replace("{" + slot + "}", replacement)
            transcript.append({"turn": index + 1, "user": text, "intent_id": intent["id"], "intent_status": "MATCH", "response": response})

    result = {
        "schema_version": "1.0",
        "mission_id": mission_id,
        "operation": "F05_CHAT_SESSION",
        "authorization_id": authorization["authorization_id"],
        "result": "PASS",
        "policy_engine_receipt_sha256": policy_receipt["receipt_sha256"],
        "messages_processed": len(messages),
        "tool_invocations": 1,
        "tool_boundary": "INTERNAL_CHAT_RESPOND_ONLY",
        "transcript": transcript,
        "session_slots": state,
        "limitations": [
            "Intent detection uses literal phrase matching only; no LLM, embeddings, semantic inference or speech recognition is used.",
            "Slot values are supplied explicitly in the input; no entity extraction is performed.",
            "Session state is returned in the artifact and is not persisted in a database.",
            "Responses are static templates; this is not generative conversation or independent safety certification.",
        ],
    }
    artifact_path = root / "artifacts" / "chatbot" / "session.json"
    artifact_bytes = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    _atomic_write(artifact_path, artifact_bytes)
    result["artifact"] = {
        "path": "artifacts/chatbot/session.json",
        "size_bytes": len(artifact_bytes),
        "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
    }
    result["receipt_sha256"] = hashlib.sha256(_canonical(result)).hexdigest()
    _atomic_write(root / "evidence" / "chat-session-receipt.json", json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return result


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ChatbotPipelineError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result
