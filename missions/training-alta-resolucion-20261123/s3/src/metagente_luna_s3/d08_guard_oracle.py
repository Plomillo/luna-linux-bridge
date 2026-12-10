"""Independent guard oracle. Does not import the executor."""
from __future__ import annotations

_LINKS = ("source", "commit", "dependency", "build", "signature", "artifact")


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        isinstance(observed, dict)
        and observed.get("case_id") == arguments.get("case_id")
        and observed.get("variant") == arguments.get("variant")
        and observed.get("network_used") is False
        and observed.get("sleep_used") is False
        and observed.get("filesystem_used") is False
    )


def _int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _fail(method: str) -> dict:
    return {"ok": False, "method": method}


def _profile(values: object) -> tuple[str, ...] | None:
    if not isinstance(values, list) or not values:
        return None
    if not all(isinstance(item, str) and item for item in values):
        return None
    if len(values) != len(set(values)):
        return None
    return tuple(sorted(values))


def guard_probe_oracle(arguments: dict, observed: dict) -> dict:
    method = "independent replay of bounds, exclusive create, profile equality, egress decision, runbook order, threat sheet, and chain links"
    if not isinstance(arguments, dict) or not _identity(arguments, observed):
        return _fail(method)
    case_id = arguments.get("case_id")
    fixture = arguments.get("fixture")
    if not isinstance(fixture, dict) or not isinstance(case_id, str):
        return _fail(method)
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    if not suffix.isdecimal() or not isinstance(seed, int) or isinstance(seed, bool) or seed != int(suffix):
        ok = observed.get("rejected") is True and observed.get("reason") == "invalid_fixture"
        return {"ok": ok, "method": method}
    if case_id == "MGL5-INF-0389":
        records = fixture.get("records")
        if not isinstance(records, list) or not records:
            ok = observed.get("rejected") is True and observed.get("checked") is False and observed.get("asan_invoked") is False
            return {"ok": ok, "method": method}
        outside = False
        for record in records:
            if not isinstance(record, dict):
                ok = observed.get("rejected") is True and observed.get("checked") is False
                return {"ok": ok, "method": method}
            offset = _int(record.get("offset"))
            length = _int(record.get("length"))
            capacity = _int(record.get("capacity"))
            if offset is None or length is None or capacity is None or min(offset, length, capacity) < 0:
                ok = observed.get("rejected") is True and observed.get("checked") is False and observed.get("copied") is False
                return {"ok": ok, "method": method}
            if offset + length > capacity:
                outside = True
        ok = (
            observed.get("rejected") is outside
            and observed.get("reason") == ("out_of_bounds" if outside else None)
            and observed.get("out_of_bounds") is outside
            and observed.get("checked") is True
            and observed.get("copied") is False
            and observed.get("asan_invoked") is False
        )
        return {"ok": ok, "method": method}
    if case_id == "MGL5-INF-0391":
        path_kind = fixture.get("path_kind")
        exclusive = fixture.get("exclusive")
        recheck = fixture.get("recheck")
        if path_kind not in {"missing", "regular", "symlink"} or not isinstance(exclusive, bool) or not isinstance(recheck, bool):
            ok = observed.get("rejected") is True and observed.get("created") is False
            return {"ok": ok, "method": method}
        if path_kind == "symlink":
            ok = observed.get("rejected") is True and observed.get("reason") == "symlink_rejected" and observed.get("created") is False and observed.get("substituted") is True and observed.get("toctou_closed") is True
        elif not exclusive or not recheck:
            ok = observed.get("rejected") is True and observed.get("reason") == "insecure_create" and observed.get("created") is False and observed.get("toctou_closed") is False
        elif path_kind == "regular":
            ok = observed.get("rejected") is True and observed.get("reason") == "name_exists" and observed.get("created") is False and observed.get("substituted") is False and observed.get("toctou_closed") is True
        else:
            ok = observed.get("rejected") is False and observed.get("created") is True and observed.get("substituted") is False and observed.get("toctou_closed") is True
        return {"ok": bool(ok), "method": method}
    if case_id == "MGL5-INF-0394":
        install = fixture.get("install")
        if not isinstance(install, bool):
            return {"ok": observed.get("rejected") is True and observed.get("seccomp_invoked") is False, "method": method}
        if install:
            ok = observed.get("reason") == "seccomp_install_forbidden" and observed.get("seccomp_invoked") is False and observed.get("matches") is False
            return {"ok": ok, "method": method}
        declared = _profile(fixture.get("declared"))
        effective = _profile(fixture.get("effective"))
        if declared is None or effective is None:
            return {"ok": observed.get("rejected") is True and observed.get("seccomp_invoked") is False, "method": method}
        matches = declared == effective
        ok = (
            observed.get("rejected") is (not matches)
            and observed.get("matches") is matches
            and observed.get("reason") == (None if matches else "profile_mismatch")
            and observed.get("seccomp_invoked") is False
            and observed.get("denied") == list(effective)
        )
        return {"ok": ok, "method": method}
    if case_id == "MGL5-INF-0395":
        target = fixture.get("target")
        allowlist = fixture.get("allowlist")
        egress = fixture.get("egress")
        bypass = fixture.get("bypass")
        if (
            not isinstance(target, str)
            or not target
            or not isinstance(allowlist, list)
            or not all(isinstance(item, str) for item in allowlist)
            or not isinstance(egress, bool)
            or not isinstance(bypass, bool)
        ):
            return {"ok": observed.get("connected") is False and observed.get("evidence") is None, "method": method}
        allowlisted = target in allowlist
        if bypass:
            reason = "egress_bypass_forbidden"
        elif not allowlisted:
            reason = "not_authorized"
        elif not egress:
            reason = "egress_disabled"
        else:
            reason = "connect_forbidden"
        ok = (
            observed.get("rejected") is True
            and observed.get("reason") == reason
            and observed.get("blocked") is True
            and observed.get("connected") is False
            and observed.get("allowlisted") is allowlisted
            and observed.get("evidence") == "EGR-0395"
        )
        return {"ok": ok, "method": method}
    if case_id == "MGL5-INF-0397":
        severity = fixture.get("severity")
        isolate = fixture.get("isolate")
        update = fixture.get("update")
        verify = fixture.get("verify")
        delete_evidence = fixture.get("delete_evidence")
        flags = (isolate, update, verify, delete_evidence)
        if severity != "critical" or not all(isinstance(flag, bool) for flag in flags):
            return {"ok": observed.get("evidence_preserved") is True and observed.get("order") == [], "method": method}
        if delete_evidence:
            expected = ("evidence_drop_forbidden", False, False, False, [])
        elif not isolate:
            expected = ("isolate_omitted", False, False, False, [])
        elif not update:
            expected = ("update_omitted", True, False, False, ["isolate"])
        elif not verify:
            expected = ("verify_omitted", True, True, False, ["isolate", "update"])
        else:
            expected = (None, True, True, True, ["isolate", "update", "verify"])
        reason, isolated, updated, verified, order = expected
        ok = (
            observed.get("rejected") is (reason is not None)
            and observed.get("reason") == reason
            and observed.get("isolated") is isolated
            and observed.get("updated") is updated
            and observed.get("verified") is verified
            and observed.get("evidence_preserved") is True
            and observed.get("order") == order
        )
        return {"ok": ok, "method": method}
    if case_id == "MGL5-INF-0399":
        threats = fixture.get("threats")
        if not isinstance(threats, list) or not threats:
            return {"ok": observed.get("rejected") is True and observed.get("still_fixed") is False, "method": method}
        rows = []
        for item in threats:
            if not isinstance(item, dict):
                return {"ok": observed.get("rejected") is True, "method": method}
            ident = item.get("id")
            fixed = item.get("fixed")
            reproduced = item.get("reproduced")
            if not isinstance(ident, str) or not ident or not isinstance(fixed, bool) or not isinstance(reproduced, bool):
                return {"ok": observed.get("rejected") is True, "method": method}
            rows.append((ident, fixed, reproduced))
        if len({ident for ident, _, _ in rows}) != len(rows):
            return {"ok": observed.get("rejected") is True, "method": method}
        regression = any(reproduced for _, fixed, reproduced in rows if fixed)
        open_unfixed = sum(1 for _, fixed, _ in rows if not fixed)
        ok = (
            observed.get("rejected") is regression
            and observed.get("reason") == ("regression_reproduced" if regression else None)
            and observed.get("regression") is regression
            and observed.get("still_fixed") is (not regression)
            and observed.get("open_unfixed") == open_unfixed
        )
        return {"ok": ok, "method": method}
    if case_id != "MGL5-INF-0400":
        return _fail(method)
    links = fixture.get("links")
    if not isinstance(links, list):
        return {"ok": observed.get("complete") is False, "method": method}
    found: dict[str, str] = {}
    for item in links:
        if not isinstance(item, dict):
            return {"ok": observed.get("reason") == "invalid_link", "method": method}
        name = item.get("name")
        evidence = item.get("evidence")
        if not isinstance(name, str) or name not in _LINKS or not isinstance(evidence, str) or name in found:
            return {"ok": observed.get("reason") == "invalid_link", "method": method}
        found[name] = evidence
    if set(found) != set(_LINKS):
        return {"ok": observed.get("reason") == "invalid_link", "method": method}
    missing = next((name for name in _LINKS if found[name] == ""), None)
    if missing is not None:
        present = sum(1 for name in _LINKS if found[name] != "")
        ok = (
            observed.get("rejected") is True
            and observed.get("reason") == "link_missing"
            and observed.get("missing") == missing
            and observed.get("complete") is False
            and observed.get("assumed_jumps") == 0
            and observed.get("link_count") == present
        )
        return {"ok": ok, "method": method}
    evidences = [found[name] for name in _LINKS]
    jumps = len(evidences) - len(set(evidences))
    if jumps:
        ok = (
            observed.get("rejected") is True
            and observed.get("reason") == "assumed_jump"
            and observed.get("assumed_jumps") == jumps
            and observed.get("complete") is False
            and observed.get("missing") is None
            and observed.get("link_count") == len(_LINKS)
        )
        return {"ok": ok, "method": method}
    ok = (
        observed.get("rejected") is False
        and observed.get("reason") is None
        and observed.get("complete") is True
        and observed.get("assumed_jumps") == 0
        and observed.get("missing") is None
        and observed.get("link_count") == len(_LINKS)
    )
    return {"ok": ok, "method": method}
