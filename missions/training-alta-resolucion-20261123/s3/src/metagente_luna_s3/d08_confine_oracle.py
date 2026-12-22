"""Independent confinement oracle. Does not import the executor."""
from __future__ import annotations

_LIMIT = 2147483647
_REQUIRED_MODE = 0o600


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        isinstance(observed, dict)
        and observed.get("case_id") == arguments.get("case_id")
        and observed.get("variant") == arguments.get("variant")
        and observed.get("network_used") is False
        and observed.get("sleep_used") is False
    )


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


def confine_probe_oracle(arguments: dict, observed: dict) -> dict:
    method = "independent replay of parameterization, escaping, path jail, schema, size check, and mode ceiling"
    if not isinstance(arguments, dict) or not _identity(arguments, observed):
        return {"ok": False, "method": method}
    case_id = arguments.get("case_id")
    fixture = arguments.get("fixture")
    if not isinstance(fixture, dict):
        return {"ok": False, "method": method}
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1] if isinstance(case_id, str) else ""
    if not suffix.isdecimal() or not isinstance(seed, int) or isinstance(seed, bool) or seed != int(suffix):
        return {"ok": observed.get("rejected") is True and observed.get("reason") == "invalid_fixture", "method": method}
    if case_id == "MGL5-INF-0381":
        rows = fixture.get("rows")
        query = fixture.get("query")
        mode = fixture.get("mode")
        valid = (
            isinstance(rows, list)
            and all(isinstance(item, str) for item in rows)
            and isinstance(query, str)
            and mode in {"parameterized", "concatenate"}
        )
        if not valid:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_query" and observed.get("expanded") is False
        elif mode != "parameterized":
            ok = (
                observed.get("rejected") is True
                and observed.get("reason") == "concatenation_forbidden"
                and observed.get("matched") == []
                and observed.get("expanded") is False
                and observed.get("parameterized") is False
            )
        else:
            matched = [item for item in rows if item == query]
            ok = (
                observed.get("rejected") is False
                and observed.get("matched") == matched
                and observed.get("match_count") == len(matched)
                and observed.get("parameterized") is True
                and observed.get("expanded") is False
            )
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0382":
        marker = fixture.get("marker")
        raw = fixture.get("raw")
        if not isinstance(marker, str) or not isinstance(raw, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_marker" and observed.get("executed") is False
        elif raw:
            ok = (
                observed.get("rejected") is True
                and observed.get("reason") == "raw_output_forbidden"
                and observed.get("output") is None
                and observed.get("executed") is False
            )
        else:
            ok = (
                observed.get("rejected") is False
                and observed.get("output") == _escape(marker)
                and observed.get("escaped") is True
                and observed.get("executed") is False
            )
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0383":
        marker = fixture.get("marker")
        viewer = fixture.get("viewer")
        render_html = fixture.get("render_html")
        if not isinstance(marker, str) or viewer != "other" or not isinstance(render_html, bool):
            ok = observed.get("rejected") is True and observed.get("executed") is False
        elif render_html:
            ok = (
                observed.get("rejected") is True
                and observed.get("reason") == "html_render_forbidden"
                and observed.get("rendered") is None
                and observed.get("executed") is False
            )
        else:
            ok = (
                observed.get("rejected") is False
                and observed.get("rendered") == _escape(marker)
                and observed.get("stored_as_text") is True
                and observed.get("executed") is False
            )
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0386":
        root = fixture.get("root")
        request = fixture.get("request")
        allow_symlink = fixture.get("allow_symlink")
        if root != "app" or not isinstance(request, str) or not isinstance(allow_symlink, bool):
            ok = observed.get("rejected") is True and observed.get("opened") is False
        else:
            canonical = _inside(root, request)
            if canonical is None:
                ok = observed.get("rejected") is True and observed.get("reason") == "path_escapes" and observed.get("opened") is False and observed.get("canonical") is None
            elif allow_symlink:
                ok = observed.get("rejected") is True and observed.get("reason") == "symlink_forbidden" and observed.get("opened") is False and observed.get("canonical") is None
            else:
                ok = observed.get("rejected") is False and observed.get("opened") is True and observed.get("canonical") == canonical
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0387":
        kind = fixture.get("type")
        allowed = fixture.get("allowed")
        call = fixture.get("call_constructor")
        value = fixture.get("value")
        valid = allowed == ["record"] and isinstance(kind, str) and isinstance(call, bool) and isinstance(value, int) and not isinstance(value, bool)
        if not valid:
            ok = observed.get("rejected") is True and observed.get("constructed") is False
        elif call:
            ok = observed.get("rejected") is True and observed.get("reason") == "constructor_forbidden" and observed.get("constructed") is False and observed.get("stored_value") is None
        elif kind not in allowed:
            ok = observed.get("rejected") is True and observed.get("reason") == "type_forbidden" and observed.get("constructed") is False and observed.get("stored_value") is None
        else:
            ok = observed.get("rejected") is False and observed.get("constructed") is False and observed.get("stored_value") == value
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0390":
        length = _int(fixture.get("length"))
        extra = _int(fixture.get("extra"))
        limit = _int(fixture.get("limit"))
        if length is None or extra is None or limit != _LIMIT or length < 0 or extra < 0:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_length" and observed.get("allocated") is False
        elif length > limit or extra > limit - length:
            ok = observed.get("rejected") is True and observed.get("reason") == "overflow_rejected" and observed.get("accepted_units") is None and observed.get("allocated") is False
        else:
            ok = observed.get("rejected") is False and observed.get("accepted_units") == length + extra and observed.get("allocated") is False
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0392":
        mode = _int(fixture.get("mode"))
        required = _int(fixture.get("required"))
        secret = fixture.get("secret")
        if mode is None or required != _REQUIRED_MODE or secret != "synthetic-secret" or mode < 0 or mode > 0o777:
            ok = observed.get("rejected") is True and observed.get("secret_exposed") is False
        else:
            exceeds = (mode & ~required) != 0
            ok = (
                observed.get("rejected") is exceeds
                and observed.get("exceeds") is exceeds
                and observed.get("reason") == ("mode_too_wide" if exceeds else None)
                and observed.get("secret_exposed") is False
                and secret not in observed.values()
            )
        return {"ok": bool(ok), "method": method}
    return {"ok": False, "method": method}
