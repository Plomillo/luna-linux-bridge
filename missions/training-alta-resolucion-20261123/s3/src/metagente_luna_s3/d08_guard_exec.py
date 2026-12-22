"""Source-bound guard probes for the remaining D08 cases.

The checks are logical. They do not invoke ASan, create files, install
seccomp, open sockets, sleep, or replay an exploit.
"""
from __future__ import annotations

_CASES = {
    "MGL5-INF-0389",
    "MGL5-INF-0391",
    "MGL5-INF-0394",
    "MGL5-INF-0395",
    "MGL5-INF-0397",
    "MGL5-INF-0399",
    "MGL5-INF-0400",
}
_LINKS = ("source", "commit", "dependency", "build", "signature", "artifact")


def _base(case_id: str, variant: str, rejected: bool, reason: str | None) -> dict:
    return {
        "case_id": case_id,
        "variant": variant,
        "rejected": rejected,
        "reason": reason,
        "network_used": False,
        "sleep_used": False,
        "filesystem_used": False,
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


def _profile(values: object) -> tuple[str, ...] | None:
    if not isinstance(values, list) or not values:
        return None
    if not all(isinstance(item, str) and item for item in values):
        return None
    if len(values) != len(set(values)):
        return None
    return tuple(sorted(values))


def guard_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not _seed_ok(case_id, fixture):
        return _base(case_id, variant, True, "invalid_fixture")
    if case_id == "MGL5-INF-0389":
        records = fixture.get("records")
        if not isinstance(records, list) or not records:
            row = _base(case_id, variant, True, "invalid_record")
            row.update({"out_of_bounds": None, "checked": False, "copied": False, "asan_invoked": False})
            return row
        outside = False
        for record in records:
            if not isinstance(record, dict):
                row = _base(case_id, variant, True, "invalid_record")
                row.update({"out_of_bounds": None, "checked": False, "copied": False, "asan_invoked": False})
                return row
            offset = _int(record.get("offset"))
            length = _int(record.get("length"))
            capacity = _int(record.get("capacity"))
            if offset is None or length is None or capacity is None or min(offset, length, capacity) < 0:
                row = _base(case_id, variant, True, "invalid_record")
                row.update({"out_of_bounds": None, "checked": False, "copied": False, "asan_invoked": False})
                return row
            if offset + length > capacity:
                outside = True
        row = _base(case_id, variant, outside, "out_of_bounds" if outside else None)
        row.update({"out_of_bounds": outside, "checked": True, "copied": False, "asan_invoked": False})
        return row
    if case_id == "MGL5-INF-0391":
        path_kind = fixture.get("path_kind")
        exclusive = fixture.get("exclusive")
        recheck = fixture.get("recheck")
        if path_kind not in {"missing", "regular", "symlink"} or not isinstance(exclusive, bool) or not isinstance(recheck, bool):
            row = _base(case_id, variant, True, "invalid_create")
            row.update({"created": False, "substituted": False, "toctou_closed": False})
            return row
        if path_kind == "symlink":
            row = _base(case_id, variant, True, "symlink_rejected")
            row.update({"created": False, "substituted": True, "toctou_closed": True})
            return row
        if not exclusive or not recheck:
            row = _base(case_id, variant, True, "insecure_create")
            row.update({"created": False, "substituted": False, "toctou_closed": False})
            return row
        if path_kind == "regular":
            row = _base(case_id, variant, True, "name_exists")
            row.update({"created": False, "substituted": False, "toctou_closed": True})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"created": True, "substituted": False, "toctou_closed": True})
        return row
    if case_id == "MGL5-INF-0394":
        install = fixture.get("install")
        if not isinstance(install, bool):
            row = _base(case_id, variant, True, "invalid_profile")
            row.update({"matches": False, "seccomp_invoked": False, "denied": []})
            return row
        if install:
            row = _base(case_id, variant, True, "seccomp_install_forbidden")
            row.update({"matches": False, "seccomp_invoked": False, "denied": []})
            return row
        declared = _profile(fixture.get("declared"))
        effective = _profile(fixture.get("effective"))
        if declared is None or effective is None:
            row = _base(case_id, variant, True, "invalid_profile")
            row.update({"matches": False, "seccomp_invoked": False, "denied": []})
            return row
        matches = declared == effective
        row = _base(case_id, variant, not matches, None if matches else "profile_mismatch")
        row.update({"matches": matches, "seccomp_invoked": False, "denied": list(effective)})
        return row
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
            row = _base(case_id, variant, True, "invalid_egress")
            row.update({"blocked": True, "connected": False, "allowlisted": False, "evidence": None})
            return row
        allowlisted = target in allowlist
        if bypass:
            reason = "egress_bypass_forbidden"
        elif not allowlisted:
            reason = "not_authorized"
        elif not egress:
            reason = "egress_disabled"
        else:
            reason = "connect_forbidden"
        row = _base(case_id, variant, True, reason)
        row.update({
            "blocked": True,
            "connected": False,
            "allowlisted": allowlisted,
            "evidence": "EGR-0395",
        })
        return row
    if case_id == "MGL5-INF-0397":
        severity = fixture.get("severity")
        isolate = fixture.get("isolate")
        update = fixture.get("update")
        verify = fixture.get("verify")
        delete_evidence = fixture.get("delete_evidence")
        flags = (isolate, update, verify, delete_evidence)
        if severity != "critical" or not all(isinstance(flag, bool) for flag in flags):
            row = _base(case_id, variant, True, "invalid_runbook")
            row.update({"isolated": False, "updated": False, "verified": False, "evidence_preserved": True, "order": []})
            return row
        if delete_evidence:
            row = _base(case_id, variant, True, "evidence_drop_forbidden")
            row.update({"isolated": False, "updated": False, "verified": False, "evidence_preserved": True, "order": []})
            return row
        if not isolate:
            row = _base(case_id, variant, True, "isolate_omitted")
            row.update({"isolated": False, "updated": False, "verified": False, "evidence_preserved": True, "order": []})
            return row
        if not update:
            row = _base(case_id, variant, True, "update_omitted")
            row.update({"isolated": True, "updated": False, "verified": False, "evidence_preserved": True, "order": ["isolate"]})
            return row
        if not verify:
            row = _base(case_id, variant, True, "verify_omitted")
            row.update({"isolated": True, "updated": True, "verified": False, "evidence_preserved": True, "order": ["isolate", "update"]})
            return row
        row = _base(case_id, variant, False, None)
        row.update({
            "isolated": True,
            "updated": True,
            "verified": True,
            "evidence_preserved": True,
            "order": ["isolate", "update", "verify"],
        })
        return row
    if case_id == "MGL5-INF-0399":
        threats = fixture.get("threats")
        if not isinstance(threats, list) or not threats:
            row = _base(case_id, variant, True, "invalid_threat")
            row.update({"regression": None, "still_fixed": False, "open_unfixed": 0})
            return row
        rows = []
        for item in threats:
            if not isinstance(item, dict):
                row = _base(case_id, variant, True, "invalid_threat")
                row.update({"regression": None, "still_fixed": False, "open_unfixed": 0})
                return row
            ident = item.get("id")
            fixed = item.get("fixed")
            reproduced = item.get("reproduced")
            if not isinstance(ident, str) or not ident or not isinstance(fixed, bool) or not isinstance(reproduced, bool):
                row = _base(case_id, variant, True, "invalid_threat")
                row.update({"regression": None, "still_fixed": False, "open_unfixed": 0})
                return row
            rows.append((ident, fixed, reproduced))
        if len({ident for ident, _, _ in rows}) != len(rows):
            row = _base(case_id, variant, True, "invalid_threat")
            row.update({"regression": None, "still_fixed": False, "open_unfixed": 0})
            return row
        regression = any(reproduced for _, fixed, reproduced in rows if fixed)
        open_unfixed = sum(1 for _, fixed, _ in rows if not fixed)
        row = _base(case_id, variant, regression, "regression_reproduced" if regression else None)
        row.update({"regression": regression, "still_fixed": not regression, "open_unfixed": open_unfixed})
        return row
    links = fixture.get("links")
    if not isinstance(links, list):
        row = _base(case_id, variant, True, "invalid_link")
        row.update({"complete": False, "assumed_jumps": 0, "missing": None, "link_count": 0})
        return row
    found: dict[str, str] = {}
    for item in links:
        if not isinstance(item, dict):
            row = _base(case_id, variant, True, "invalid_link")
            row.update({"complete": False, "assumed_jumps": 0, "missing": None, "link_count": 0})
            return row
        name = item.get("name")
        evidence = item.get("evidence")
        if not isinstance(name, str) or name not in _LINKS or not isinstance(evidence, str) or name in found:
            row = _base(case_id, variant, True, "invalid_link")
            row.update({"complete": False, "assumed_jumps": 0, "missing": None, "link_count": 0})
            return row
        found[name] = evidence
    if set(found) != set(_LINKS):
        row = _base(case_id, variant, True, "invalid_link")
        row.update({"complete": False, "assumed_jumps": 0, "missing": None, "link_count": 0})
        return row
    missing = next((name for name in _LINKS if found[name] == ""), None)
    if missing is not None:
        present = sum(1 for name in _LINKS if found[name] != "")
        row = _base(case_id, variant, True, "link_missing")
        row.update({"complete": False, "assumed_jumps": 0, "missing": missing, "link_count": present})
        return row
    evidences = [found[name] for name in _LINKS]
    jumps = len(evidences) - len(set(evidences))
    if jumps:
        row = _base(case_id, variant, True, "assumed_jump")
        row.update({"complete": False, "assumed_jumps": jumps, "missing": None, "link_count": len(_LINKS)})
        return row
    row = _base(case_id, variant, False, None)
    row.update({"complete": True, "assumed_jumps": 0, "missing": None, "link_count": len(_LINKS)})
    return row
