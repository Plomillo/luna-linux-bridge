"""Independent D03 engineering oracles; intentionally separate from executors."""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import PurePosixPath


def _ok(observed: dict, **expected) -> bool:
    return all(observed.get(key) == value for key, value in expected.items())


def race_counter_oracle(arguments: dict, observed: dict) -> dict:
    expected = arguments["threads"] * arguments["increments"]
    totals = observed.get("totals", [])
    ok = (observed.get("rejected") is False and observed.get("repetitions") == 100
          and len(totals) == 100 and all(type(value) is int and value == expected for value in totals)
          and observed.get("all_exact") is True)
    return {"ok": ok, "expected_total_per_round": expected, "rounds_checked": len(totals),
            "method": "independent arithmetic invariant over all 100 captured rounds"}


def deadlock_oracle(arguments: dict, observed: dict) -> dict:
    cycle = observed.get("cycle")
    ok = (observed.get("rejected") is False and observed.get("cycle_detected") is True
          and observed.get("timeout_prevented_permanent_wait") is True
          and cycle == ["thread-A:lock-1->lock-2", "thread-B:lock-2->lock-1"]
          and 0 <= observed.get("elapsed_seconds", -1) <= arguments["timeout_seconds"] + 0.2)
    return {"ok": ok, "method": "independent wait-for-cycle and bounded-duration checks"}


def mutex_oracle(arguments: dict, observed: dict) -> dict:
    expected = arguments["workers"] * arguments["iterations"]
    ok = (observed.get("rejected") is False and observed.get("visits") == expected
          and observed.get("expected_visits") == expected and observed.get("maximum_active") == 1
          and observed.get("unprotected_overlap") is False)
    return {"ok": ok, "expected_visits": expected, "method": "mutual-exclusion invariant and independent product"}


def atomic_oracle(arguments: dict, observed: dict) -> dict:
    expected = arguments["workers"] * arguments["increments"]
    return {"ok": _ok(observed, rejected=False, value=expected, expected=expected, race_free=True),
            "expected": expected, "method": "closed-form counter invariant"}


def queue_oracle(arguments: dict, observed: dict) -> dict:
    n = arguments["messages"]
    ok = (observed.get("rejected") is False and observed.get("produced") == n
          and observed.get("consumed") == n and observed.get("unique") == n
          and observed.get("ordered") is True and observed.get("lost") == 0
          and observed.get("duplicates") == 0 and observed.get("queue_capacity") == arguments["queue_capacity"])
    return {"ok": ok, "expected_messages": n, "method": "independent cardinality, uniqueness, and order invariants"}


def immutable_oracle(arguments: dict, observed: dict) -> dict:
    expected_sum = sum(arguments["values"])
    digest = hashlib.sha256(json.dumps(["shared", tuple(arguments["values"])]).encode()).hexdigest()
    checksums = observed.get("checksums", [])
    ok = (observed.get("rejected") is False and observed.get("reader_count") == arguments["readers"]
          and observed.get("sums") == [expected_sum] * arguments["readers"]
          and checksums == [digest] * arguments["readers"] and observed.get("write_rejected") is True
          and observed.get("unchanged") is True and observed.get("digest") == digest)
    return {"ok": ok, "method": "immutable value reconstruction and independent digest"}


def api_oracle(arguments: dict, observed: dict) -> dict:
    payload = arguments["payload"]
    if not isinstance(payload, dict) or not {"name", "email"} <= payload.keys():
        expected = 400
    elif not isinstance(payload["name"], str) or not payload["name"].strip() or not isinstance(payload["email"], str) or "@" not in payload["email"]:
        expected = 422
    elif set(payload) != {"name", "email"}:
        expected = 400
    else:
        expected = 201
    return {"ok": observed.get("status") == expected, "expected_status": expected,
            "method": "independent API contract decision table"}


def idempotency_oracle(arguments: dict, observed: dict) -> dict:
    repeats = arguments["repeats"]
    return {"ok": (observed.get("rejected") is False and observed.get("requests") == repeats
                   and observed.get("effects") == 1 and observed.get("unique_effects") == 1
                   and observed.get("responses_equal") is True
                   and observed.get("effect", {}).get("payload") == arguments["payload"]),
            "method": "at-most-once effect invariant"}


def pagination_oracle(arguments: dict, observed: dict) -> dict:
    total = arguments["total"]
    expected_sizes = [100] * (total // 100) + ([total % 100] if total % 100 else [])
    return {"ok": (observed.get("rejected") is False and observed.get("page_sizes") == expected_sizes
                   and observed.get("returned") == total and observed.get("unique_ids") == total
                   and observed.get("first") == "record-0000"
                   and observed.get("last") == f"record-{total - 1:04d}"
                   and observed.get("no_omissions") is True),
            "method": "independent page partition and sequence cardinality"}


def validation_oracle(arguments: dict, observed: dict) -> dict:
    expected = []
    for value in arguments["values"]:
        if value is None:
            expected.append({"accepted": False, "reason": "null"})
        elif not isinstance(value, str):
            expected.append({"accepted": False, "reason": "type"})
        elif value == "":
            expected.append({"accepted": False, "reason": "empty"})
        elif len(value) > 16:
            expected.append({"accepted": False, "reason": "too_long"})
        else:
            expected.append({"accepted": True, "normalized": value})
    return {"ok": observed.get("rejected") is False and observed.get("results") == expected
            and observed.get("corruption") is False, "method": "independent input partition table"}


def sql_oracle(arguments: dict, observed: dict) -> dict:
    payload = arguments["payload"]
    expected = ["luna"] if payload == "luna" else ["diego"] if payload == "diego" else []
    return {"ok": observed.get("rejected") is False and observed.get("rows") == expected
            and observed.get("matched") == len(expected) and observed.get("query_parameterized") is True,
            "method": "independent fixed-row comparison; injection string remains data"}


def path_oracle(arguments: dict, observed: dict) -> dict:
    requested = arguments["requested"]
    candidate = PurePosixPath("/sandbox/downloads") / requested
    parts = []
    for part in candidate.parts:
        if part in ("", "/", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    canonical = "/" + "/".join(parts)
    allowed = canonical == "/sandbox/downloads" or canonical.startswith("/sandbox/downloads/")
    return {"ok": observed.get("rejected") is False and observed.get("canonical") == canonical
            and observed.get("allowed") is allowed and observed.get("blocked_escape") is (not allowed),
            "method": "independent POSIX component normalization and root containment"}


def refactor_oracle(arguments: dict, observed: dict) -> dict:
    values = [((arguments["seed"] + i) * 17) % 997 for i in range(arguments["count"])]
    expected = [3 * value - 7 for value in values]
    digest = hashlib.sha256(json.dumps(expected).encode()).hexdigest()
    return {"ok": observed.get("rejected") is False and observed.get("cases") == 100
            and observed.get("identical") is True and observed.get("reference_digest") == digest
            and observed.get("refactored_digest") == digest
            and observed.get("complexity") == {"original": "O(1)", "refactored": "O(1)"},
            "method": "independent closed-form reference vector"}


def modular_oracle(arguments: dict, observed: dict) -> dict:
    values = arguments["values"]
    if any(not isinstance(value, int) or isinstance(value, bool) for value in values):
        return {"ok": observed.get("rejected") is True and observed.get("reason") == "integer_list_required",
                "method": "independent fixture type validation"}
    return {"ok": observed.get("rejected") is False and observed.get("total") == sum(values)
            and observed.get("repository_type") == "in_memory_fake" and observed.get("persisted") is False
            and observed.get("business_logic_independent") is True,
            "method": "independent sum over injected fixture"}


def mutation_suite_oracle(arguments: dict, observed: dict) -> dict:
    rows = observed.get("mutations", {})
    variant = arguments["variant"]
    expected_names = {"substitution"} if variant == "one_mutant" else {"substitution", "off_by_one"}
    ok = (observed.get("rejected") is False and observed.get("known_cases") == 20
          and observed.get("variant") == variant and observed.get("suite_ok") is True
          and set(rows) == expected_names and all(row.get("killed") is True for row in rows.values())
          and observed.get("both_killed") is (variant != "one_mutant"))
    return {"ok": ok, "method": "independent mutation operator and fixture-vector adjudication"}


def integration_oracle(arguments: dict, observed: dict) -> dict:
    row = observed.get("row")
    ok = (observed.get("rejected") is False and observed.get("inserted") is True
          and observed.get("recovered") is True and isinstance(row, dict)
          and row.get("id") == 1 and row.get("name") == arguments["name"]
          and row.get("email") == arguments["email"] and observed.get("integrity") == "ok")
    return {"ok": ok, "method": "independent expected-record and SQLite integrity contract"}


def acceptance_oracle(arguments: dict, observed: dict) -> dict:
    given = bool(arguments["name"].strip()) and "@" in arguments["email"]
    when = given and arguments["consent"] is True
    ok = (observed.get("rejected") is False and observed.get("given") is given
          and observed.get("when") is when and observed.get("then", {}).get("created") is when
          and observed.get("contract_satisfied") is when)
    return {"ok": ok, "method": "independent Given/When/Then truth table"}


def fuzz_oracle(arguments: dict, observed: dict) -> dict:
    rng = random.Random(arguments["seed"])
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789=;\x00\xff"
    accepted = rejected = 0
    for _ in range(arguments["iterations"]):
        sample = "".join(rng.choice(alphabet) for _ in range(rng.randrange(0, 40)))
        valid = sample.count("=") == 1
        if valid:
            key, content = sample.split("=", 1)
            valid = bool(key) and key.isidentifier() and bool(content) and all(32 <= ord(ch) <= 126 for ch in sample)
        accepted += int(valid)
        rejected += int(not valid)
    return {"ok": observed.get("rejected") is False and observed.get("iterations") == arguments["iterations"]
            and observed.get("accepted") == accepted and observed.get("invalid_rejected") == rejected
            and observed.get("crashes") == 0 and observed.get("corruption") is False,
            "method": "separately implemented deterministic grammar and seeded input generator"}


def mutation_detection_oracle(arguments: dict, observed: dict) -> dict:
    return {"ok": observed.get("rejected") is False and observed.get("fixtures") == 21
            and observed.get("mutation_detected") is True and observed.get("first_failing_input") == -10
            and observed.get("failing_test") == "test_double_preserves_exact_value",
            "method": "independent expected output for 21 integer fixtures"}


def reproducible_oracle(arguments: dict, observed: dict) -> dict:
    source = arguments["source_text"].encode("utf-8")
    expected_meta = json.dumps({"commit": arguments["commit_id"], "environment": "equivalent"}, sort_keys=True).encode()
    # Canonical USTAR archive construction is repeated independently by the oracle.
    import io
    import tarfile
    def archive() -> bytes:
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for name, data in (("src/module.py", source), ("BUILD.json", expected_meta)):
                item = tarfile.TarInfo(name)
                item.size = len(data)
                item.mtime = 0
                item.uid = item.gid = 0
                item.uname = item.gname = ""
                item.mode = 0o644
                tar.addfile(item, io.BytesIO(data))
        return out.getvalue()
    expected = archive()
    digest = hashlib.sha256(expected).hexdigest()
    return {"ok": observed.get("rejected") is False and observed.get("commit_id") == arguments["commit_id"]
            and observed.get("build_a_sha256") == digest
            and observed.get("identical") is (not arguments.get("perturb_second", False))
            and observed.get("build_b_sha256") == (digest if not arguments.get("perturb_second", False) else hashlib.sha256(expected + b"non-reproducible-environment-marker").hexdigest())
            and observed.get("artifact_bytes") == len(expected),
            "method": "independent canonical archive reconstruction and digest comparison"}
