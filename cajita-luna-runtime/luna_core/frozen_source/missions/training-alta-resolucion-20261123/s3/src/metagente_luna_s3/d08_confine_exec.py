"""Source-bound confinement probes for seven D08 cases.

No sockets, no sleeps, no filesystem, and no constructor calls.
A normal rejection is the contract success when the source operation is itself a blocked input.
"""
from __future__ import annotations

_CASES = {
    "MGL5-INF-0381",
    "MGL5-INF-0382",
    "MGL5-INF-0383",
    "MGL5-INF-0386",
    "MGL5-INF-0387",
    "MGL5-INF-0390",
    "MGL5-INF-0392",
}
_LIMIT = 2147483647
_REQUIRED_MODE = 0o600


def _base(case_id: str, variant: str, rejected: bool, reason: str | None) -> dict:
    return {
        "case_id": case_id,
        "variant": variant,
        "rejected": rejected,
        "reason": reason,
        "network_used": False,
        "sleep_used": False,
    }


def _seed_ok(case_id: str, fixture: dict) -> bool:
    if not isinstance(fixture, dict):
        return False
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    return suffix.isdecimal() and isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


def _int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _inside(root: str, request: str) -> str | None:
    if request.startswith("/") or "\\" in request or "\x00" in request:
        return None
    stack: list[str] = []
    for piece in request.split("/"):
        if piece in {"", "."}:
            continue
        if piece == "..":
            if not stack:
                return None
            stack.pop()
            continue
        stack.append(piece)
    if not stack or stack[0] != root:
        return None
    return "/".join(stack)


def confine_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not _seed_ok(case_id, fixture):
        return _base(case_id, variant, True, "invalid_fixture")
    if case_id == "MGL5-INF-0381":
        rows = fixture.get("rows")
        query = fixture.get("query")
        mode = fixture.get("mode")
        if (
            not isinstance(rows, list)
            or any(not isinstance(item, str) for item in rows)
            or not isinstance(query, str)
            or mode not in {"parameterized", "concatenate"}
        ):
            row = _base(case_id, variant, True, "invalid_query")
            row.update({"matched": [], "match_count": 0, "parameterized": False, "expanded": False})
            return row
        if mode != "parameterized":
            row = _base(case_id, variant, True, "concatenation_forbidden")
            row.update({"matched": [], "match_count": 0, "parameterized": False, "expanded": False})
            return row
        matched = [item for item in rows if item == query]
        row = _base(case_id, variant, False, None)
        row.update({
            "matched": matched,
            "match_count": len(matched),
            "parameterized": True,
            "expanded": False,
        })
        return row
    if case_id == "MGL5-INF-0382":
        marker = fixture.get("marker")
        raw = fixture.get("raw")
        if not isinstance(marker, str) or not isinstance(raw, bool):
            row = _base(case_id, variant, True, "invalid_marker")
            row.update({"output": None, "escaped": False, "executed": False})
            return row
        if raw:
            row = _base(case_id, variant, True, "raw_output_forbidden")
            row.update({"output": None, "escaped": False, "executed": False})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"output": _escape(marker), "escaped": True, "executed": False})
        return row
    if case_id == "MGL5-INF-0383":
        marker = fixture.get("marker")
        viewer = fixture.get("viewer")
        render_html = fixture.get("render_html")
        if not isinstance(marker, str) or viewer != "other" or not isinstance(render_html, bool):
            row = _base(case_id, variant, True, "invalid_marker")
            row.update({"rendered": None, "stored_as_text": False, "executed": False})
            return row
        if render_html:
            row = _base(case_id, variant, True, "html_render_forbidden")
            row.update({"rendered": None, "stored_as_text": False, "executed": False})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"rendered": _escape(marker), "stored_as_text": True, "executed": False})
        return row
    if case_id == "MGL5-INF-0386":
        root = fixture.get("root")
        request = fixture.get("request")
        allow_symlink = fixture.get("allow_symlink")
        if root != "app" or not isinstance(request, str) or not isinstance(allow_symlink, bool):
            row = _base(case_id, variant, True, "invalid_path")
            row.update({"opened": False, "canonical": None})
            return row
        canonical = _inside(root, request)
        if canonical is None:
            row = _base(case_id, variant, True, "path_escapes")
            row.update({"opened": False, "canonical": None})
            return row
        if allow_symlink:
            row = _base(case_id, variant, True, "symlink_forbidden")
            row.update({"opened": False, "canonical": None})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"opened": True, "canonical": canonical})
        return row
    if case_id == "MGL5-INF-0387":
        kind = fixture.get("type")
        allowed = fixture.get("allowed")
        call = fixture.get("call_constructor")
        value = fixture.get("value")
        if allowed != ["record"] or not isinstance(kind, str) or not isinstance(call, bool) or not isinstance(value, int) or isinstance(value, bool):
            row = _base(case_id, variant, True, "invalid_object")
            row.update({"constructed": False, "stored_value": None})
            return row
        if call:
            row = _base(case_id, variant, True, "constructor_forbidden")
            row.update({"constructed": False, "stored_value": None})
            return row
        if kind not in allowed:
            row = _base(case_id, variant, True, "type_forbidden")
            row.update({"constructed": False, "stored_value": None})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"constructed": False, "stored_value": value})
        return row
    if case_id == "MGL5-INF-0390":
        length = _int(fixture.get("length"))
        extra = _int(fixture.get("extra"))
        limit = _int(fixture.get("limit"))
        if length is None or extra is None or limit != _LIMIT or length < 0 or extra < 0:
            row = _base(case_id, variant, True, "invalid_length")
            row.update({"accepted_units": None, "allocated": False})
            return row
        if length > limit or extra > limit - length:
            row = _base(case_id, variant, True, "overflow_rejected")
            row.update({"accepted_units": None, "allocated": False})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"accepted_units": length + extra, "allocated": False})
        return row
    mode = _int(fixture.get("mode"))
    required = _int(fixture.get("required"))
    secret = fixture.get("secret")
    if mode is None or required != _REQUIRED_MODE or secret != "synthetic-secret" or mode < 0 or mode > 0o777:
        row = _base(case_id, variant, True, "invalid_mode")
        row.update({"exceeds": None, "secret_exposed": False})
        return row
    exceeds = (mode & ~required) != 0
    row = _base(case_id, variant, exceeds, "mode_too_wide" if exceeds else None)
    row.update({"exceeds": exceeds, "secret_exposed": False})
    return row
