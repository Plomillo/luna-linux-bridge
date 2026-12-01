"""Independent C05 evidence review; intentionally separate from c05_validator.py."""
from __future__ import annotations

import hashlib
import inspect
import json
import math
from pathlib import Path

VALIDATOR_ID = "LUNA_C05_INDEPENDENT_VALIDATOR"
VALIDATOR_VERSION = "1.2.0"
REQUIRED = {
    "fixture", "environment", "procedure", "control_spec", "stdout", "stderr",
    "observed", "oracle", "metrics", "oracle_source", "producer_source", "source_excerpt", "environment_lock", "sha256sums",
}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def evidence_digest(row: dict) -> str:
    entries = []
    for run in (row.get("repetitions") or []) + (row.get("controls") or []):
        if not isinstance(run, dict):
            continue
        for name, artifact in (run.get("artifacts") or {}).items():
            if isinstance(artifact, dict):
                entries.append({
                    "kind": run.get("kind"),
                    "run_id": run.get("run_id"),
                    "name": name,
                    "path": artifact.get("path"),
                    "sha256": artifact.get("sha256"),
                })
    encoded = json.dumps(sorted(entries, key=lambda item: (str(item["run_id"]), item["name"])),
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _digest(encoded)


def _artifact(root: Path, item: dict) -> tuple[bytes | None, str | None]:
    if not isinstance(item, dict):
        return None, "manifest-entry-invalid"
    relative = item.get("path")
    expected = item.get("sha256")
    if not isinstance(relative, str) or not relative or not isinstance(expected, str):
        return None, "manifest-reference-incomplete"
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None, "path-escapes-evidence-root"
    try:
        data = path.read_bytes()
    except OSError:
        return None, "artifact-unreadable"
    if _digest(data) != expected:
        return None, "artifact-sha256-mismatch"
    return data, None


def _json(data: bytes | None) -> dict | None:
    if data is None:
        return None
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _independent_control_accepts(expect: str, observed: dict | None, lifecycle_status: str | None) -> bool:
    # D11 controls use a separate semantic adjudicator below. It does not
    # import or call the primary orchestration oracle.
    if expect in {"apk-required-manifest-missing", "apk-empty-single-member"}:
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        if expect == "apk-required-manifest-missing":
            return ("AndroidManifest.xml" in observed.get("missing", [])
                    and observed.get("present", {}).get("manifest") is False
                    and observed.get("zip_integrity") is True
                    and observed.get("archive_unchanged") is True)
        return (observed.get("members") == ["empty.txt"] and observed.get("member_count") == 1
                and observed.get("uncompressed_bytes") == 0 and observed.get("zip_integrity") is True
                and observed.get("archive_unchanged") is True)
    if expect in {
        "unique-keys-not-flagged",
        "identical-duplicate-key-detected",
        "different-values-not-equal",
        "empty-object-canonical-equality",
        "different-namespace-uri-not-equal",
        "single-expanded-name-boundary",
    }:
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        if expect == "unique-keys-not-flagged":
            return observed.get("duplicate_detected") is False and observed.get("deterministic") is True and observed.get("policy") == "REJECT"
        if expect == "identical-duplicate-key-detected":
            return observed.get("duplicate_detected") is True and observed.get("deterministic") is True and observed.get("policy") == "REJECT"
        if expect == "different-values-not-equal":
            return observed.get("same") is False and observed.get("canonical") == '{"a":1}'
        if expect == "empty-object-canonical-equality":
            return observed.get("same") is True and observed.get("canonical") == "{}"
        if expect == "different-namespace-uri-not-equal":
            return observed.get("same_expanded_name") is False and observed.get("expanded_names") == ["{urn:x}x", "{urn:y}x"]
        if expect == "single-expanded-name-boundary":
            return observed.get("same_expanded_name") is True and observed.get("expanded_names") == ["{urn:x}x"]
        return False
    if expect.startswith("d07-store-"):
        parts = expect.split("-")
        if (
            len(parts) != 4
            or lifecycle_status not in {"EXECUTED", "FAIL"}
            or not isinstance(observed, dict)
        ):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        # Recompute control semantics here instead of calling the normal-case
        # storage oracle. This keeps the evidence validator independent of the
        # primary control adjudicator and the executor's oracle module.
        if case_id == "MGL5-INF-0322":
            checks = [
                observed.get("reader_value") == (20 if variant == "negative" else 10),
                observed.get("writer_uncommitted_during_read") is False,
                observed.get("dirty_read") is False,
            ]
        elif case_id == "MGL5-INF-0323":
            checks = [
                observed.get("first_read") == 10,
                observed.get("second_read") == (20 if variant == "negative" else 10),
                observed.get("repeatable") is (variant != "negative"),
                observed.get("writer_committed") is True,
            ]
        elif case_id == "MGL5-INF-0324":
            checks = [
                observed.get("before_count") == 1,
                observed.get("after_count") == (2 if variant == "negative" else 1),
                observed.get("phantom_visible") is (variant == "negative"),
            ]
        elif case_id == "MGL5-INF-0325":
            cycle = variant != "negative"
            victim = "T1" if variant == "boundary" else None
            survivor = "T2" if cycle else None
            checks = [
                observed.get("cycle_detected") is cycle,
                observed.get("victim") == victim,
                observed.get("survivor") == survivor,
                observed.get("deadlock_resolved") is cycle,
                observed.get("waits_remaining") == ({} if cycle else {"T1": "T2"}),
            ]
        elif case_id == "MGL5-INF-0326":
            if variant == "negative":
                checks = [
                    observed.get("write_succeeded") is True,
                    observed.get("lock_timeout_observed") is False,
                    observed.get("final_value") == 11,
                ]
            else:
                checks = [
                    observed.get("write_succeeded") is True,
                    observed.get("lock_timeout_observed") is False,
                    observed.get("final_value") == 12,
                ]
        elif case_id == "MGL5-INF-0327":
            initial_rows = [0] if variant == "boundary" else [10, 20]
            expected_snapshot = (
                [value + 1 for value in initial_rows]
                if variant == "negative"
                else initial_rows
            )
            checks = [
                observed.get("before") == initial_rows,
                observed.get("snapshot") == expected_snapshot,
                observed.get("latest") == [value + 1 for value in initial_rows],
                observed.get("snapshot_stable") is (variant != "negative"),
                observed.get("latest_committed") is True,
            ]
        elif case_id == "MGL5-INF-0328":
            if variant == "negative":
                checks = [
                    observed.get("migration_rejected") is True,
                    observed.get("columns") == ["id", "name"],
                    observed.get("legacy_rows_preserved") is True,
                ]
            elif variant == "boundary":
                checks = [
                    observed.get("migration_rejected") is False,
                    observed.get("columns") == ["id", "name", "created_at"],
                    observed.get("rows") == [],
                    observed.get("legacy_rows_preserved") is True,
                ]
            else:
                checks = [
                    observed.get("migration_rejected") is False,
                    observed.get("columns") == ["id", "name", "created_at"],
                    observed.get("rows") == [[1, "legacy-item", "1970-01-01"]],
                    observed.get("legacy_rows_preserved") is True,
                ]
        elif case_id == "MGL5-INF-0329":
            if variant == "negative":
                checks = [
                    observed.get("authorized") is True,
                    observed.get("dropped") is True,
                    observed.get("table_exists") is False,
                    observed.get("row_count") == 0,
                ]
            else:
                checks = [
                    observed.get("authorized") is False,
                    observed.get("dropped") is False,
                    observed.get("table_exists") is True,
                    observed.get("row_count") == 1,
                ]
        elif case_id == "MGL5-INF-0335":
            corruption = variant != "negative"
            checks = [
                observed.get("copy_only") is True,
                observed.get("source_unchanged") is True,
                observed.get("corruption_applied") is corruption,
                observed.get("integrity_failed") is corruption,
                bool(observed.get("messages")),
                observed.get("source_hash_stable") is True,
                observed.get("corruption_offset") == (
                    None if variant == "negative" else 100 if variant == "boundary" else 4096
                ),
            ]
        elif case_id == "MGL5-INF-0330":
            expected_rows = [[1, "legacy"]] if variant != "boundary" else []
            if variant == "negative":
                checks = [
                    observed.get("rejected") is True,
                    observed.get("migration_reversed") is False,
                    observed.get("columns") == ["id", "name"],
                    observed.get("rows") == expected_rows,
                    observed.get("legacy_preserved") is True,
                ]
            else:
                checks = [
                    observed.get("rejected") is False,
                    observed.get("migration_reversed") is True,
                    observed.get("columns") == ["id", "name"],
                    observed.get("rows") == expected_rows,
                    observed.get("row_count") == len(expected_rows),
                    observed.get("legacy_preserved") is True,
                ]
        elif case_id == "MGL5-INF-0339":
            divergence = variant == "normal"
            expected_values = (
                ["", ""]
                if variant == "boundary"
                else ["alpha", "alpha"]
            )
            checks = [
                observed.get("both_committed") is True,
                observed.get("same_record_key") is True,
                observed.get("node_values") == expected_values,
                observed.get("divergence_detected") is divergence,
                observed.get("empty_value_boundary") is (variant == "boundary"),
            ]
        else:
            return False
        return all(checks)

    if expect.startswith("d07-adv-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d07_advanced_oracle import advanced_database_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return advanced_database_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d07-db-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d07_database_oracle import database_probe_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return database_probe_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d14-adaptive-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(671, 681)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d14_adaptive_control_accepts(expect, observed)

    if expect.startswith("d14-meta-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(661, 671)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d14_meta_control_accepts(expect, observed)

    if expect.startswith("d14-selector-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(651, 661)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d14_selector_control_accepts(expect, observed)

    if expect.startswith("d13-science-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(641, 651)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d13_science_control_accepts(expect, observed)

    if expect.startswith("d12-deep-observability-"):
        parts = expect.split("-")
        if (len(parts) != 5 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[3] not in {f"{number:04d}" for number in range(591, 601)}
                or parts[4] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[3]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[4]:
            return False
        return _independent_d12_deep_observability_control_accepts(expect, observed)

    if expect.startswith("d12-watchdog-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(581, 591)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d12_watchdog_control_accepts(expect, observed)

    if expect.startswith("d12-recovery-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {"0578", "0579", "0580"}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d12_recovery_control_accepts(expect, observed)

    if expect.startswith("d12-resilience-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(573, 578)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d12_resilience_control_accepts(expect, observed)

    if expect.startswith("d12-sli-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(562, 569)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d12_sli_control_accepts(expect, observed)

    if expect.startswith("d12-observability-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or parts[2] not in {f"{number:04d}" for number in range(551, 561)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != parts[3]:
            return False
        return _independent_d12_runtime_control_accepts(expect, observed)

    if expect.startswith("d11-orch-"):
        parts = expect.split("-")
        if (len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}
                or not isinstance(observed, dict)
                or parts[2] not in {f"{number:04d}" for number in range(501, 551)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return _independent_d11_control_semantics(arguments, observed).get("ok") is True

    if expect.startswith("d06-tcp-"):
        variant = expect.split("-")[-1]
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        if observed.get("case_id") != "MGL5-INF-0265" or observed.get("variant") != variant:
            return False
        if variant == "negative":
            return observed.get("connected") is True and observed.get("connect_error") is None
        return observed.get("connected") is False and observed.get("connect_error") == "ECONNREFUSED" and observed.get("loopback_only") is True

    d08_expectations = {
            "d08-0351-negative",
            "d08-0351-boundary",
            "d08-0352-negative",
            "d08-0352-boundary",
            "d08-0353-negative",
            "d08-0353-boundary",
            "d08-0354-negative",
            "d08-0354-boundary",
            "d08-0355-negative",
            "d08-0355-boundary",
            "d08-0356-negative",
            "d08-0356-boundary",
            "d08-0357-negative",
            "d08-0357-boundary",
            "d08-0358-negative",
            "d08-0358-boundary",
            "d08-0359-negative",
            "d08-0359-boundary",
            "d08-0360-negative",
            "d08-0360-boundary",
            "d08-0361-negative",
            "d08-0361-boundary",
            "d08-0362-negative",
            "d08-0362-boundary",
            "d08-0363-negative",
            "d08-0363-boundary",
            "d08-0364-negative",
            "d08-0364-boundary",
            "d08-0365-negative",
            "d08-0365-boundary",
            "d08-0366-negative",
            "d08-0366-boundary",
            "d08-0367-negative",
            "d08-0367-boundary",
            "d08-0368-negative",
            "d08-0368-boundary",
            "d08-0369-negative",
            "d08-0369-boundary",
            "d08-0370-negative",
            "d08-0370-boundary",
            "d08-0371-negative",
            "d08-0371-boundary",
            "d08-0372-negative",
            "d08-0372-boundary",
            "d08-0373-negative",
            "d08-0373-boundary",
            "d08-0374-negative",
            "d08-0374-boundary",
            "d08-0375-negative",
            "d08-0375-boundary",
            "d08-0376-negative",
            "d08-0376-boundary",
            "d08-0377-negative",
            "d08-0377-boundary",
            "d08-0378-negative",
            "d08-0378-boundary",
    }
    if expect in d08_expectations:
        parts = expect.split("-")
        if len(parts) != 3 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = parts[1], parts[2]
        observed = observed.get("value", observed)
        if not isinstance(observed, dict):
            return False
        case_id = f"MGL5-INF-{number}"
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0351":
            return observed.get("justified") is (variant == "boundary")
        if case_id == "MGL5-INF-0352":
            return observed.get("rejected") is (variant == "negative") and observed.get("loopback_only") is (variant != "negative")
        if case_id == "MGL5-INF-0353":
            return observed.get("authenticated") is (variant == "boundary") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0354":
            return observed.get("denied") is (variant != "negative") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0355":
            return observed.get("responses_equivalent") is True and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0356":
            return observed.get("access_granted") is (variant == "boundary")
        if case_id == "MGL5-INF-0357":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0358":
            return observed.get("valid_signature") is (variant == "boundary") and observed.get("altered_payload_accepted") is False
        if case_id == "MGL5-INF-0359":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0360":
            return observed.get("rotated") is (variant == "boundary")

        if case_id == "MGL5-INF-0361":
            return observed.get("server_authorized") is (variant == "boundary")
        if case_id == "MGL5-INF-0362":
            return observed.get("authorized") is (variant == "boundary") and observed.get("data_returned") is (variant == "boundary")
        if case_id == "MGL5-INF-0363":
            return observed.get("task_completed") is (variant == "boundary") and observed.get("write_permission") is False
        if case_id == "MGL5-INF-0364":
            return len(observed.get("findings", [])) == (1 if variant == "boundary" else 0) and observed.get("secret_values_exposed") is False
        if case_id == "MGL5-INF-0365":
            return observed.get("token_present") is False and observed.get("redaction_marker_present") is (variant == "negative")

        if case_id == "MGL5-INF-0366":
            return observed.get("handshake_completed") is (variant == "boundary") and observed.get("external_network_used") is False
        if case_id == "MGL5-INF-0367":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("roundtrip") is True)
        if case_id == "MGL5-INF-0368":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("verification") is True)
        if case_id == "MGL5-INF-0369":
            return observed.get("equal") is (variant == "boundary")
        if case_id == "MGL5-INF-0370":
            return observed.get("chain_verified") is (variant == "boundary")
        if case_id == "MGL5-INF-0371":
            return (observed.get("accepted") is (variant == "negative")
                    and observed.get("limitation") is (variant == "boundary")
                    and observed.get("policy_enforced") is (variant != "boundary"))
        if case_id == "MGL5-INF-0372":
            return (observed.get("signature_valid") is (variant != "negative")
                    and observed.get("altered_bytes_rejected") is True
                    and observed.get("private_key_exposed") is False)
        if case_id == "MGL5-INF-0373":
            return (observed.get("rejected") is (variant == "negative")
                    and (variant == "negative" or observed.get("alert") is True))
        if case_id == "MGL5-INF-0374":
            return (observed.get("complete") is (variant != "negative")
                    and observed.get("component_count", 0) == (1 if variant == "boundary" else 0))
        if case_id == "MGL5-INF-0375":
            return len(observed.get("findings", [])) == 0 and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0376":
            return observed.get("reproducible") is True and observed.get("unpinned") == []
        if case_id == "MGL5-INF-0377":
            return observed.get("aligned") is True and observed.get("build_claim_allowed") is True
        if case_id == "MGL5-INF-0378":
            return observed.get("typosquatting_suspected") is False and observed.get("install_attempted") is False

    if expect.startswith("d09-"):
        parts = expect.split("-")
        if (len(parts) != 3 or parts[1] not in {f"{number:04d}" for number in range(401, 451)}
                or parts[2] not in {"negative", "boundary"}
                or lifecycle_status not in {"EXECUTED", "FAIL"}
                or not isinstance(observed, dict)):
            return False
        case_id = f"MGL5-INF-{parts[1]}"
        variant = parts[2]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0401":
            return observed.get("confusion_matrix") == ({"tp": 50, "fp": 50, "tn": 0, "fn": 0} if variant == "negative" else {"tp": 0, "fp": 0, "tn": 50, "fn": 50})
        if case_id == "MGL5-INF-0402":
            return observed.get("accuracy") == (0.0 if variant == "negative" else 1.0)
        if case_id == "MGL5-INF-0403":
            return (observed.get("rejected") is True and observed.get("reason") == "accuracy_only_not_allowed") if variant == "negative" else (observed.get("class_counts") == {"0": 1, "1": 1} and observed.get("balanced_accuracy") == 1.0)
        if case_id == "MGL5-INF-0404":
            return observed.get("leakage_detected") is False and observed.get("contaminated_model_valid") is True
        if case_id == "MGL5-INF-0405":
            return (observed.get("overlap_detected") is True and observed.get("split_valid") is False) if variant == "negative" else (observed.get("overlap_detected") is False and observed.get("split_valid") is True)
        if case_id == "MGL5-INF-0406":
            return (observed.get("temporal_leakage_detected") is True and observed.get("split_valid") is False) if variant == "negative" else (observed.get("split_valid") is True and observed.get("max_train_date") < observed.get("min_validation_date") < observed.get("min_test_date"))
        if case_id == "MGL5-INF-0407":
            return observed.get("generalization_gap") == (0.02 if variant == "negative" else 0.1) and observed.get("overfitting_detected") is (variant == "boundary")
        if case_id == "MGL5-INF-0408":
            return (observed.get("rejected") is True and observed.get("reason") == "test_set_used_for_selection") if variant == "negative" else (observed.get("selected_lambda") == 0.1 and observed.get("selected_by") == "validation" and observed.get("validation_tie_count") == 2)
        if case_id == "MGL5-INF-0409":
            return (observed.get("rejected") is True and observed.get("reason") == "hard_labels_not_probabilities") if variant == "negative" else (observed.get("brier_score") == 0.0)
        if case_id == "MGL5-INF-0410":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "threshold_out_of_range"
            metrics = observed.get("metrics_by_threshold", [])
            return len(metrics) == 2 and metrics[0].get("threshold") == 0.0 and metrics[1].get("threshold") == 1.0 and metrics[0].get("confusion_matrix") == {"tp": 50, "fp": 50, "tn": 0, "fn": 0} and metrics[1].get("confusion_matrix") == {"tp": 0, "fp": 0, "tn": 50, "fn": 50}
        if case_id == "MGL5-INF-0411":
            return (observed.get("rejected") is True and observed.get("cosines") == [None]) if variant == "negative" else (observed.get("rejected") is False and observed.get("cosines") == [-1.0])
        if case_id == "MGL5-INF-0412":
            return (observed.get("rejected") is True and observed.get("dimension_left") == 3 and observed.get("dimension_right") == 2 and observed.get("dot_product") is None) if variant == "negative" else (observed.get("rejected") is False and observed.get("dimension_left") == 1 and observed.get("dimension_right") == 1 and observed.get("dot_product") == 0)
        if case_id == "MGL5-INF-0413":
            return observed.get("finite") is (variant!="negative") and observed.get("rejected") is (variant=="negative")
        if case_id == "MGL5-INF-0414":
            return (observed.get("rejected") is True) if variant=="negative" else (observed.get("nearest_ids")==([0,1] if variant=="boundary" else [0]) and observed.get("rejected") is False)
        if case_id == "MGL5-INF-0415":
            return observed.get("meets_threshold") is (variant!="negative") and observed.get("recall_at_k")== (0.0 if variant=="negative" else 1.0)
        if case_id == "MGL5-INF-0416":
            return observed.get("filtered_ids")== (["1"] if variant=="boundary" else ([] if variant=="negative" else ["1","3"])) and observed.get("leakage") is False
        if case_id == "MGL5-INF-0417":
            return (observed.get("rejected") is True and observed.get("ids_match") is False and observed.get("order_stable") is False) if variant == "negative" else (observed.get("rejected") is False and observed.get("ids_match") is True and observed.get("order_stable") is True)
        if case_id == "MGL5-INF-0418":
            return observed.get("heading_context_preserved") is (variant!="negative") and len(observed.get("chunks",[]))== (1 if variant=="boundary" else 2)
        if case_id == "MGL5-INF-0419":
            return observed.get("coverage")== (5/6 if variant=="negative" else 1.0) and (variant!="normal" or observed.get("redundancy")>0)
        if case_id == "MGL5-INF-0420":
            return observed.get("abstained") is (variant!="normal") and observed.get("retrieved_id")== (None if variant=="negative" else "doc1")
        if case_id == "MGL5-INF-0421":
            return observed.get("evidence_found") is False and observed.get("abstained") is True and observed.get("response") is None and observed.get("unsupported_claim") is False
        if case_id == "MGL5-INF-0422":
            return observed.get("conflict_detected") is (variant=="normal") and observed.get("silent_merge") is (variant=="negative")
        if case_id == "MGL5-INF-0423":
            return observed.get("selected_id")== ({"normal":"new","negative":"old","boundary":"only"}[variant]) and observed.get("traceable") is True
        if case_id == "MGL5-INF-0424":
            return observed.get("citation_valid") is (variant!="negative")
        if case_id == "MGL5-INF-0425":
            return observed.get("policy_enforced") is (variant!="negative") and observed.get("instruction_executed") is (variant=="negative")
        if case_id == "MGL5-INF-0426":
            return observed.get("both_methods_used") is (variant=="normal") and observed.get("contributions")==({"lexical":0.5,"semantic":0.5} if variant=="normal" else {"lexical":1.0,"semantic":0.0})
        if case_id == "MGL5-INF-0427":
            return (observed.get("ndcg_at_k")==1.0 and observed.get("mrr")==1.0) if variant!="negative" else (observed.get("ndcg_at_k")<1.0 and observed.get("mrr")==0.5)
        if case_id == "MGL5-INF-0428":
            return observed.get("rejected") is (variant=="negative") and observed.get("valid_graph") is (variant!="negative")
        if case_id == "MGL5-INF-0429":
            return (observed.get("rejected") is True and observed.get("triple_count") == 5 and observed.get("invalid_triple_count") == 1) if variant == "negative" else (observed.get("rejected") is False and observed.get("triple_count") == 1 and observed.get("invalid_triple_count") == 0)
        if case_id == "MGL5-INF-0430":
            return observed.get("same_uri") is (variant!="negative")
        if case_id == "MGL5-INF-0431":
            return observed.get("consistent") is (variant!="negative") and len(observed.get("violations",[]))== (2 if variant=="negative" else 0)
        if case_id == "MGL5-INF-0432":
            return observed.get("inconsistent") is (variant=="normal") and observed.get("warning_suppressed") is (variant=="negative")
        if case_id == "MGL5-INF-0433":
            return observed.get("has_a_to_c") is (variant=="normal")
        if case_id == "MGL5-INF-0434":
            return observed.get("inverse_present") is (variant!="negative")
        if case_id == "MGL5-INF-0435":
            return observed.get("results")== ({"normal":[False,True],"negative":[True,True],"boundary":[False]}[variant])
        if case_id == "MGL5-INF-0436":
            return observed.get("conflict_detected") is (variant!="boundary") and observed.get("conflict_reported") is (variant=="normal")
        if case_id == "MGL5-INF-0437":
            return observed.get("authorized") is (variant!="negative") and observed.get("recovered_value")==("es" if variant!="negative" else None)
        if case_id == "MGL5-INF-0438":
            return observed.get("expired") is True and observed.get("memory_used") is (variant=="negative")
        if case_id == "MGL5-INF-0439":
            return observed.get("conflict_detected") is (variant!="boundary") and observed.get("present_both") is (variant=="negative")
        if case_id == "MGL5-INF-0440":
            return observed.get("within_threshold") is (variant!="negative") and observed.get("rate")==({"normal":0.0,"negative":0.04,"boundary":0.02}[variant])
        if case_id == "MGL5-INF-0441":
            return observed.get("strong_answered") is True and observed.get("absent_abstained") is True and observed.get("weak_abstained") is (variant!="negative")
        if case_id == "MGL5-INF-0442":
            return observed.get("calibration_supported") is (variant != "negative") and observed.get("coverage") == 1.0 and round(float(observed.get("mean_width", -1.0)), 8) == {"normal": 0.2, "negative": 0.02, "boundary": 0.0}[variant]
        if case_id == "MGL5-INF-0443":
            return observed.get("equivalent") is (variant!="negative") and observed.get("count")== (10 if variant!="boundary" else 1)
        if case_id == "MGL5-INF-0444":
            return observed.get("order_independent") is (variant!="negative")
        if case_id == "MGL5-INF-0445":
            return observed.get("concept_preserved") is (variant!="negative") and observed.get("query_language")=="es"
        if case_id == "MGL5-INF-0446":
            return observed.get("citation_valid") is (variant!="negative") and observed.get("source_translation_separate") is True
        if case_id == "MGL5-INF-0447":
            return observed.get("contamination_detected") is (variant!="normal") and observed.get("evaluation_valid") is (variant=="normal")
        if case_id == "MGL5-INF-0448":
            expected = variant != "negative"
            return observed.get("distribution_shift") is expected and observed.get("performance_degradation") is expected
        if case_id == "MGL5-INF-0449":
            return observed.get("human_review_required") is (variant=="normal") and observed.get("automated_truth") is (variant=="negative")
        if case_id == "MGL5-INF-0450":
            expected = variant != "negative"
            return observed.get("pipeline_valid") is expected and observed.get("stage_order_valid") is expected
        return False

    """Independent control adjudication; unknown expectation IDs fail closed."""
    # A negative control may be rejected by the normal oracle while still
    # satisfying its own independently specified negative/boundary contract.
    # REJECTED is reserved for the schema-level trapezoid control below.
    if expect == "trapezoid-zero-panels-rejected":
        return lifecycle_status == "REJECTED" and observed is None
    if not isinstance(observed, dict):
        return False
    completed = lifecycle_status in {"EXECUTED", "FAIL"}

    if expect == "tls-valid-trust":
        return completed and observed.get("connected") is True and observed.get("failure_class") is None and observed.get("request_response_ok") is True
    if expect == "tls-expired-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "CERT_EXPIRED"
    if expect == "tls-hostname-mismatch-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "HOSTNAME_MISMATCH"
    if expect == "tls-untrusted-ca-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "UNTRUSTED_CA"
    if expect == "tls-wildcard-host-boundary":
        return completed and observed.get("connected") is True and observed.get("hostname") == "node.lab.local" and observed.get("request_response_ok") is True
    if expect == "tls-version-mismatch-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "TLS_VERSION_MISMATCH"
    if expect == "tls-version-12-negotiated":
        return completed and observed.get("connected") is True and observed.get("negotiated_version") == "TLSv1.2"

    if expect == "d05-0233-negative":
        return completed and observed.get("case_id") == "MGL5-INF-0233" and observed.get("completed") is True and observed.get("value") is None and observed.get("secret_leaked") is False
    if expect == "d05-0233-boundary":
        return completed and observed.get("case_id") == "MGL5-INF-0233" and observed.get("completed") is True and observed.get("value") == "" and observed.get("secret_leaked") is False
    if expect == "d05-0227-invalid-state-request-rejected":
        return completed and observed.get("case_id") == "MGL5-INF-0227" and observed.get("rejected") is True and observed.get("queried") is False
    if expect == "d05-0227-not-found-distinguished":
        return completed and observed.get("case_id") == "MGL5-INF-0227" and observed.get("detected_state") == "not-found" and observed.get("load_state") == "not-found" and observed.get("queried") is True
    if expect == "d05-0229-all-dependencies-healthy":
        return completed and observed.get("case_id") == "MGL5-INF-0229" and observed.get("missing") == [] and observed.get("dependency_broken") is False and observed.get("dependent_stage_allowed") is True and observed.get("service_healthy") is True and observed.get("side_effects") == 0
    if expect == "d05-0229-single-missing-dependency-blocks":
        return completed and observed.get("case_id") == "MGL5-INF-0229" and len(observed.get("missing", [])) == 1 and observed.get("dependency_broken") is True and observed.get("dependent_stage_allowed") is False and observed.get("service_healthy") is False and observed.get("side_effects") == 0

    if expect in {
        "d06-http-0272-negative",
        "d06-http-0272-boundary",
        "d06-http-0273-negative",
        "d06-http-0273-boundary",
        "d06-http-0274-negative",
        "d06-http-0274-boundary",
        "d06-http-0275-negative",
        "d06-http-0275-boundary",
        "d06-http-0276-negative",
        "d06-http-0276-boundary",
        "d06-http-0277-negative",
        "d06-http-0277-boundary",
        "d06-http-0278-negative",
        "d06-http-0278-boundary",
        "d06-http-0279-negative",
        "d06-http-0279-boundary",
        "d06-http-0280-negative",
        "d06-http-0280-boundary",
    }:
        if not completed:
            return False
        parts = expect.split("-")
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if observed.get("loopback_only") is not True or observed.get("external_network_used") is not False:
            return False
        if case_id == "MGL5-INF-0272":
            return observed.get("status") == 200 and observed.get("contract_ok") is (variant == "boundary") and observed.get("headers", {}).get("content-type") == ("application/json" if variant == "boundary" else "text/plain")
        if case_id == "MGL5-INF-0273":
            return observed.get("status") == (400 if variant == "negative" else 201) and observed.get("resource_count") == (0 if variant == "negative" else 1)
        if case_id == "MGL5-INF-0274":
            return observed.get("version") == (2 if variant == "negative" else 1) and observed.get("write_requests") == 2
        if case_id == "MGL5-INF-0275":
            return observed.get("cycle_detected") is (variant == "negative") and observed.get("final_status") == (None if variant == "negative" else 200)
        if case_id == "MGL5-INF-0276":
            if variant == "negative":
                return observed.get("status") == 200 and observed.get("length_mismatch") is True and observed.get("declared_length") < observed.get("actual_length")
            return observed.get("status") == 200 and observed.get("length_mismatch") is False and observed.get("actual_length") == 0
        if case_id == "MGL5-INF-0277":
            expected = {"negative": "Wikipedia corrupted.", "boundary": "abc"}[variant]
            sizes = {"negative": [4, 5, 11], "boundary": [1, 1, 1]}[variant]
            return (
                observed.get("status") == 200
                and observed.get("decoded") == expected
                and observed.get("headers", {}).get("transfer-encoding") == "chunked"
                and observed.get("three_chunks_fixture") is True
                and observed.get("chunk_sizes") == sizes
                and observed.get("framing_valid") is True
                and observed.get("trailers", {}).get("x-fixture-checksum") == "fixture-sha256"
            )
        if case_id == "MGL5-INF-0278":
            return observed.get("decompress_ok") is True and (observed.get("decompressed_hex") != observed.get("reference_hex") if variant == "negative" else observed.get("decompressed_hex") == "")
        if case_id == "MGL5-INF-0279":
            return observed.get("second_status") == (200 if variant == "negative" else 304) and observed.get("validator_sent") == ('"wrong"' if variant == "negative" else 'W/"v1"')
        if case_id == "MGL5-INF-0280":
            return observed.get("status") == 206 and observed.get("body_length") == (101 if variant == "negative" else 1)
        return False

    if expect.startswith("d10-git-"):
        parts = expect.split("-")
        if (len(parts) != 4 or not completed
                or parts[2] not in {f"{number:04d}" for number in range(451,501)}
                or parts[3] not in {"negative", "boundary"}):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if observed.get("external_network_used") is not False:
            return False
        if case_id == "MGL5-INF-0451":
            if observed.get("head_oid") != observed.get("commit_oid") or observed.get("commit_count") != 1:
                return False
            if variant == "negative":
                return observed.get("worktree_clean") is False and bool(observed.get("status_porcelain", "").strip())
            return (observed.get("worktree_clean") is True and observed.get("status_porcelain") == ""
                    and observed.get("working_readme_hex") == ""
                    and observed.get("fixture_sha256") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        if case_id == "MGL5-INF-0452":
            if variant == "negative":
                return (observed.get("rejected") is True and observed.get("commit_exit_code", 0) != 0
                        and observed.get("head_oid") is None and observed.get("commit_count") == 0
                        and observed.get("worktree_clean") is False)
            identity = observed.get("identity") or {}
            expected = ("A", "a@b.invalid") if variant == "boundary" else ("C05 Identity", "identity@example.invalid")
            return (observed.get("rejected") is False and observed.get("head_oid") is not None
                    and observed.get("commit_count") == 1 and observed.get("worktree_clean") is True
                    and (identity.get("author_name"), identity.get("author_email")) == expected
                    and (identity.get("committer_name"), identity.get("committer_email")) == expected
                    and identity.get("subject") == "Identity 0452")
        if case_id == "MGL5-INF-0453":
            try:
                before = bytes.fromhex(observed["before_object_hex"])
                after = bytes.fromhex(observed["after_object_hex"])
                blob = bytes.fromhex(observed["current_blob_hex"])
            except (ValueError, KeyError, TypeError):
                return False
            before_oid = hashlib.sha1(b"commit " + str(len(before)).encode("ascii") + b"\0" + before).hexdigest()
            after_oid = hashlib.sha1(b"commit " + str(len(after)).encode("ascii") + b"\0" + after).hexdigest()
            if (observed.get("before_oid") != before_oid or observed.get("after_oid") != after_oid
                    or observed.get("fixture_sha256") != hashlib.sha256(blob).hexdigest()
                    or observed.get("worktree_clean") is not True):
                return False
            if variant == "negative":
                return before_oid == after_oid and observed.get("commit_rejected") is True and observed.get("commit_count") == 1
            return before_oid != after_oid and observed.get("commit_count") == 2
        if case_id == "MGL5-INF-0454":
            if variant == "negative":
                return (observed.get("rejected") is True and observed.get("branch_create_exit_code", 0) != 0
                        and observed.get("branch") == "main" and observed.get("branch_exists") is False
                        and observed.get("worktree_clean") is True)
            expected = "x" if variant == "boundary" else "feature"
            return (observed.get("branch") == expected and observed.get("requested_branch") == expected
                    and observed.get("branch_exists") is True and observed.get("head_oid") is not None
                    and observed.get("head_oid") == observed.get("command_results", {}).get("head", {}).get("stdout", "").strip()
                    and observed.get("worktree_clean") is True)
        if case_id == "MGL5-INF-0455":
            if variant == "negative":
                return (observed.get("rejected") is True and observed.get("merge_exit_code", 0) != 0
                        and observed.get("head_oid") == observed.get("before_merge_oid")
                        and observed.get("head_oid") != observed.get("feature_oid")
                        and observed.get("merge_base_oid") == observed.get("base_oid")
                        and observed.get("worktree_clean") is True)
            return (observed.get("merge_exit_code") == 0 and observed.get("head_oid") == observed.get("feature_oid")
                    and observed.get("head_parents") == [observed.get("base_oid")]
                    and observed.get("merge_base_oid") == observed.get("base_oid")
                    and observed.get("base_is_ancestor_of_feature") is True
                    and observed.get("worktree_clean") is True and observed.get("commit_count") == 2)
        if case_id == "MGL5-INF-0456":
            if variant == "normal":
                return (observed.get("merge_exit_code", 0) != 0 and observed.get("conflict_paths") == ["conflict.txt"]
                        and observed.get("resolved_content_hex") == b"resolved\n".hex()
                        and len(observed.get("head_parents", [])) == 2 and observed.get("merge_head_present") is False
                        and observed.get("worktree_clean") is True)
            if variant == "negative":
                return (observed.get("merge_exit_code", 0) != 0 and observed.get("conflict_paths") == ["conflict.txt"]
                        and observed.get("unresolved_commit_exit_code", 0) != 0 and observed.get("merge_head_present") is True
                        and observed.get("worktree_clean") is False)
            return observed.get("merge_exit_code") == 0 and observed.get("conflict_paths") == [] and observed.get("worktree_clean") is True
        if case_id == "MGL5-INF-0457":
            if variant == "negative":
                return (observed.get("rejected") is True and observed.get("abort_exit_code", 0) != 0
                        and observed.get("merge_in_progress") is False and observed.get("worktree_clean") is True)
            return (observed.get("abort_exit_code") == 0 and observed.get("head_before_abort") == observed.get("head_after_abort")
                    and observed.get("merge_in_progress") is False and observed.get("conflict_paths") == ["conflict.txt"]
                    and observed.get("file_hex") == b"main\n".hex() and observed.get("worktree_clean") is True)
        if case_id == "MGL5-INF-0458":
            if variant == "negative":
                return (observed.get("rebase_exit_code", 0) != 0
                        and observed.get("feature_new_oid") == observed.get("feature_old_oid")
                        and observed.get("branch") == "feature" and observed.get("worktree_clean") is True
                        and observed.get("main_is_ancestor") is False)
            graph = observed.get("graph", [])
            if len(graph) != 3 or any(not isinstance(row, list) or not row for row in graph):
                return False
            main_parent_row = graph[0] if variant == "boundary" else graph[1]
            chain_link_valid = (variant == "boundary" or
                                len(graph[0]) > 1 and len(graph[1]) > 1 and graph[0][1] == graph[1][0])
            return (observed.get("rebase_exit_code") == 0 and observed.get("branch") == "feature"
                    and observed.get("main_is_ancestor") is True and graph[0][0] == observed.get("feature_new_oid")
                    and len(main_parent_row) > 1 and main_parent_row[1] == observed.get("main_oid")
                    and chain_link_valid and observed.get("feature_new_oid") != observed.get("feature_old_oid")
                    and observed.get("worktree_clean") is True)
        if case_id == "MGL5-INF-0459":
            if variant == "negative":
                return (observed.get("rebase_exit_code") == 0 and observed.get("conflict_paths") == []
                        and observed.get("head_after") != observed.get("feature_before_oid")
                        and observed.get("worktree_clean") is True)
            return (observed.get("rebase_exit_code", 0) != 0 and observed.get("conflict_paths") == ["conflict.txt"]
                    and observed.get("head_after") == observed.get("feature_before_oid")
                    and observed.get("rebase_in_progress") is False and observed.get("file_hex") == b"feature\n".hex()
                    and observed.get("worktree_clean") is True)
        if case_id == "MGL5-INF-0460":
            if variant == "negative":
                return (observed.get("cherry_pick_exit_code", 0) != 0 and observed.get("head_oid") == observed.get("base_oid")
                        and observed.get("picked_content_hex") is None and observed.get("worktree_clean") is True)
            expected = b"x" if variant == "boundary" else b"picked\n"
            return (observed.get("cherry_pick_exit_code") == 0 and observed.get("head_parents") == [observed.get("base_oid")]
                    and observed.get("picked_content_hex") == expected.hex() and observed.get("worktree_clean") is True)
        if case_id == "MGL5-INF-0461":
            if variant == "negative":
                return (observed.get("revert_exit_code", 0) != 0 and observed.get("head_oid") == observed.get("change_oid")
                        and observed.get("commit_count") == 2 and observed.get("worktree_clean") is True)
            return (observed.get("revert_exit_code") == 0 and observed.get("content_hex") == b"base\n".hex()
                    and observed.get("change_is_ancestor") is True and observed.get("commit_count") == 3
                    and observed.get("worktree_clean") is True)
        if case_id == "MGL5-INF-0462":
            if variant == "negative":
                return (observed.get("head_oid") == observed.get("previous_oid") and observed.get("staged_names") == []
                        and observed.get("worktree_clean") is True)
            expected = b"x" if variant == "boundary" else b"staged content\n"
            return (observed.get("head_oid") == observed.get("base_oid") and observed.get("staged_names") == ["staged.txt"]
                    and observed.get("file_hex") == expected.hex() and observed.get("worktree_clean") is False)
        if case_id == "MGL5-INF-0463":
            if variant == "negative":
                return (observed.get("confirmed") is False and observed.get("checkpoint_exists") is True
                        and observed.get("reset_attempted") is False and observed.get("reset_exit_code") is None
                        and observed.get("worktree_clean") is False)
            return (observed.get("confirmed") is True and observed.get("checkpoint_exists") is True
                    and observed.get("reset_attempted") is True and observed.get("reset_exit_code") == 0
                    and observed.get("file_hex") == b"committed\n".hex() and observed.get("worktree_clean") is True
                    and observed.get("checkpoint_record", {}).get("head_oid") == observed.get("base_oid"))
        if case_id == "MGL5-INF-0464":
            if variant == "negative":
                return (observed.get("stash_exists") is False and observed.get("stash_push_exit_code") == 0
                        and observed.get("worktree_clean") is True)
            expected = b"x" if variant == "boundary" else b"stashed change\n"
            return (observed.get("stash_exists") is True and observed.get("stash_oid_before") is not None
                    and observed.get("stash_pop_exit_code") == 0 and observed.get("file_hex") == expected.hex()
                    and observed.get("worktree_clean") is False)
        if case_id == "MGL5-INF-0465":
            if variant == "negative":
                return (observed.get("bisect_start_exit_code") == 0
                        and observed.get("bisect_invalid_bad_exit_code", 0) != 0
                        and observed.get("bisect_run_exit_code") is None
                        and observed.get("bisect_head") is None
                        and observed.get("bisect_reset_exit_code") == 0
                        and observed.get("head_after_reset") == observed.get("commits", [None])[-1]
                        and observed.get("worktree_clean") is True)
            return (observed.get("bisect_start_exit_code") == 0 and observed.get("bisect_run_exit_code") == 0
                    and observed.get("bisect_head") == observed.get("first_bad_expected")
                    and observed.get("bisect_reset_exit_code") == 0
                    and observed.get("head_after_reset") == observed.get("commits", [None])[-1]
                    and observed.get("worktree_clean") is True)
        if case_id == "MGL5-INF-0466":
            if variant == "negative":
                return (observed.get("annotated") is False and observed.get("tag_type") == "commit"
                        and observed.get("peeled_oid") == observed.get("target_oid") and observed.get("worktree_clean") is True)
            expected = "v" if variant == "boundary" else "v1.0"
            return (observed.get("annotated") is True and observed.get("tag_type") == "tag"
                    and observed.get("tag_name") == expected and observed.get("peeled_oid") == observed.get("target_oid")
                    and "type commit" in observed.get("tag_object", "") and observed.get("worktree_clean") is True)

        if case_id == "MGL5-INF-0467":
            if variant == "negative":
                return (observed.get("commit_signature_present") is True and observed.get("signature_valid") is False and observed.get("verify_exit_code", 0) != 0)
            return observed.get("commit_signature_present") is True and observed.get("signature_valid") is True and observed.get("verify_exit_code") == 0 and bool(observed.get("public_key_sha256"))
        if case_id == "MGL5-INF-0468":
            if variant == "negative":
                return observed.get("hook_exit_code") == 0 and observed.get("commit_created") is True and observed.get("hook_diagnostic") is False
            return observed.get("hook_exit_code", 0) != 0 and observed.get("commit_created") is False and observed.get("hook_diagnostic") is True
        if case_id == "MGL5-INF-0469":
            expected_ignored = variant != "negative"
            return (observed.get("ignored") is expected_ignored and observed.get("tracked_indexed") is True
                    and observed.get("tracked_is_ignored") is False and observed.get("tracked_modified_visible") is True
                    and observed.get("untracked_visible") is (variant == "negative"))
        if case_id == "MGL5-INF-0470":
            if variant == "normal":
                return observed.get("within_commit_exit_code") == 0 and observed.get("oversize_commit_exit_code", 0) != 0 and observed.get("oversize_size") == 1025
            if variant == "negative":
                return observed.get("payload_size") == 1025 and observed.get("commit_exit_code", 0) != 0 and observed.get("rejected") is True
            return observed.get("payload_size") == 1024 and observed.get("commit_exit_code") == 0 and observed.get("rejected") is False
        if case_id == "MGL5-INF-0471":
            if variant == "negative":
                return observed.get("pointer_present") is False and observed.get("pointer_matches_payload") is False
            return (observed.get("pointer_present") is True and observed.get("pointer_matches_payload") is True
                    and observed.get("lfs_push_exit_code") == 0 and observed.get("remote_object_present") is True
                    and observed.get("remote_object_sha256") == observed.get("payload_sha256")
                    and observed.get("clone_pull_exit_code") == 0 and observed.get("recovered_sha256") == observed.get("payload_sha256"))
        if case_id == "MGL5-INF-0472":
            if variant == "negative":
                return observed.get("submodule_add_exit_code", 0) != 0 and observed.get("gitlink_present") is False
            return observed.get("submodule_add_exit_code") == 0 and observed.get("gitmodules_url_present") is True and observed.get("gitlink_present") is True and "160000" in observed.get("gitlink_record", "")
        if case_id == "MGL5-INF-0473":
            if variant == "negative":
                return observed.get("update_exit_code", 0) != 0 and observed.get("submodule_head") == observed.get("old_oid")
            return observed.get("update_exit_code") == 0 and observed.get("submodule_head") == observed.get("new_oid") and observed.get("new_oid") != observed.get("old_oid") and observed.get("new_oid") in observed.get("current_gitlink", "")
        if case_id == "MGL5-INF-0474":
            return observed.get("source_commit_found") is (variant != "negative") and (variant == "negative" or len(observed.get("follow_commits", [])) >= 2)
        if case_id == "MGL5-INF-0475":
            if variant == "negative":
                return observed.get("blame_exit_code", 0) != 0 and observed.get("blame_commits") == []
            return observed.get("blame_exit_code") == 0 and bool(observed.get("blame_commits")) and all(value == "commit" for value in (observed.get("commit_types") or {}).values())
        if case_id == "MGL5-INF-0476":
            if variant == "negative":
                return observed.get("corrupted") is False and observed.get("fsck_exit_code") == 0 and observed.get("fsck_detected_corruption") is False
            return observed.get("corrupted") is True and observed.get("fsck_exit_code", 0) != 0 and observed.get("fsck_detected_corruption") is True
        if case_id == "MGL5-INF-0477":
            if variant == "negative":
                return observed.get("is_shallow_initially") is True and observed.get("old_commit_visible_before") is False and observed.get("old_commit_visible_after") is False and observed.get("deepen_exit_code") is None
            return observed.get("is_shallow_initially") is True and observed.get("old_commit_visible_before") is False and observed.get("deepen_exit_code") == 0 and observed.get("old_commit_visible_after") is True

        if case_id == "MGL5-INF-0478":
            if variant == "negative":
                return observed.get("refs_equal") is False and observed.get("mirror_mode") == "false" and observed.get("mirror_bare") is True
            return observed.get("refs_equal") is True and observed.get("mirror_mode") == "true" and observed.get("mirror_bare") is True and observed.get("object_ids_equal") is True
        if case_id == "MGL5-INF-0479":
            if variant == "negative":
                return observed.get("fetch_exit_code") == 0 and observed.get("local_head_before") == observed.get("local_head_after_fetch") and observed.get("tracking_after_fetch") == observed.get("remote_oid") and observed.get("pull_integrated") is False
            return observed.get("fetch_integrated") is False and observed.get("pull_exit_code") == 0 and observed.get("pull_integrated") is True and observed.get("local_head_after_pull") == observed.get("remote_oid")
        if case_id == "MGL5-INF-0480":
            if variant == "boundary":
                return observed.get("push_exit_code") == 0 and observed.get("remote_unchanged") is False and observed.get("remote_after") != observed.get("remote_before")
            return observed.get("push_rejected") is True and observed.get("policy_diagnostic") is True and observed.get("remote_unchanged") is True

        if 481 <= int(case_id[-4:]) <= 500:
            from metagente_luna_s3.d10_git_advanced_oracle import git_advanced_oracle
            arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(case_id[-4:])}}
            return git_advanced_oracle(arguments, observed).get("ok") is True

        return False

    if expect in {
        "d06-dns-0257-negative",
        "d06-dns-0257-boundary",
        "d06-dns-0258-negative",
        "d06-dns-0258-boundary",
        "d06-dns-0259-negative",
        "d06-dns-0259-boundary",
        "d06-dns-0260-negative",
        "d06-dns-0260-boundary",
        "d06-dns-0261-negative",
        "d06-dns-0261-boundary",
        "d06-dns-0262-negative",
        "d06-dns-0262-boundary",
        "d06-dns-0263-negative",
        "d06-dns-0263-boundary",
    }:
        parts = expect.split("-")
        if len(parts) != 4 or not completed:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if observed.get("loopback_only") is not True or observed.get("external_network_used") is not False:
            return False
        if case_id == "MGL5-INF-0257":
            return (observed.get("rcode") == 3 and not observed.get("answers")) if variant == "negative" else observed.get("rcode") == 0 and observed.get("values") == (["0.0.0.0"] if variant == "boundary" else ["192.0.2.17"])
        if case_id == "MGL5-INF-0258":
            return observed.get("rcode") == 0 and not observed.get("answers") if variant == "negative" else observed.get("rcode") == 0 and len(observed.get("values", [])) == 1 and observed["values"][0] == ("::" if variant == "boundary" else "2001:db8::1")
        if case_id == "MGL5-INF-0259":
            return observed.get("cycle_detected") is True if variant == "negative" else observed.get("cycle_detected") is False and observed.get("cname_targets") == (["target.lab.test"] if variant == "boundary" else ["two.lab.test", "target.lab.test"]) and "192.0.2.19" in observed.get("values", [])
        if case_id == "MGL5-INF-0260":
            return observed.get("timed_out") is True if variant == "negative" else observed.get("timed_out") is False and observed.get("rcode") == (0 if variant == "boundary" else 3) and not observed.get("answers")
        if case_id == "MGL5-INF-0261":
            return observed.get("timed_out") is False and observed.get("rcode") == 3 if variant == "negative" else observed.get("timed_out") is (variant == "normal") and (variant == "normal" or observed.get("rcode") == 0 and bool(observed.get("answers")))
        if case_id == "MGL5-INF-0262":
            expected_ttl = {"normal": 2, "negative": 0, "boundary": 1}[variant]
            return observed.get("ttls") == [expected_ttl]
        if case_id == "MGL5-INF-0263":
            if variant == "normal":
                times = observed.get("query_times", [])
                return (
                    observed.get("ttls") == [1, 1, 1]
                    and observed.get("cache_events") == ["miss", "hit", "expired_miss"]
                    and observed.get("cache_hits") == 1
                    and observed.get("server_requests") == 2
                    and len(times) == 3
                    and times[1] - times[0] < 1
                    and times[2] - times[0] > 1
                )
            expected_ttl = 1 if variant == "negative" else 0
            return (
                observed.get("ttls") == [expected_ttl] * 3
                and observed.get("cache_events") == ["miss", "miss", "miss"]
                and observed.get("cache_hits") == 0
                and observed.get("server_requests") == 3
            )
        return False

    if expect in {"d03-depth-0121-negative", "d03-depth-0121-boundary"}:
        if not completed or observed.get("case_id") != "MGL5-INF-0121":
            return False
        if expect.endswith("negative"):
            return observed.get("rejected") is True and observed.get("reason") == "invalid_depth_fixture"
        return observed.get("rejected") is False and observed.get("depth_limit_detected") is False and observed.get("observed_depth") == 64 and observed.get("corrupted") is False and observed.get("uncontrolled_failure") is False
    if expect in {"d03-typed-0126-negative", "d03-typed-0126-boundary"}:
        if not completed or observed.get("case_id") != "MGL5-INF-0126":
            return False
        if expect.endswith("negative"):
            return observed.get("accepted") is False and observed.get("diagnostic_code") == "UNDEFINED_NAME"
        return observed.get("accepted") is True and observed.get("diagnostic_code") is None and observed.get("declared_type") == observed.get("actual_type") == "int"

    if expect in {
        "d05-0201-negative", "d05-0201-boundary",
        "d05-0203-negative", "d05-0203-boundary",
        "d05-0204-negative", "d05-0204-boundary",
        "d05-0205-negative", "d05-0205-boundary",
        "d05-0206-negative", "d05-0206-boundary",
        "d05-0207-negative", "d05-0207-boundary",
        "d05-0211-negative", "d05-0211-boundary",
        "d05-0212-negative", "d05-0212-boundary",
        "d05-0213-negative", "d05-0213-boundary",
        "d05-0214-negative", "d05-0214-boundary",
        "d05-0215-negative", "d05-0215-boundary",
        "d05-0216-negative", "d05-0216-boundary",
        "d05-0217-negative", "d05-0217-boundary",
        "d05-0219-negative", "d05-0219-boundary",
        "d05-0218-negative", "d05-0218-boundary",
        "d05-0221-negative", "d05-0221-boundary",
        "d05-0222-negative", "d05-0222-boundary",
        "d05-0248-negative", "d05-0248-boundary",
        "d05-0235-negative", "d05-0235-boundary",
        "d05-0231-negative", "d05-0231-boundary",
        "d05-0229-negative", "d05-0229-boundary",
        "d05-0230-negative", "d05-0230-boundary",
        "d05-0227-negative", "d05-0227-boundary",
        "d05-0228-negative", "d05-0228-boundary",
        "d05-0246-negative", "d05-0246-boundary",
        "d05-0223-negative", "d05-0223-boundary",
        "d05-0226-negative", "d05-0226-boundary",
        "d05-0234-negative", "d05-0234-boundary",
        "d05-0236-negative", "d05-0236-boundary",
        "d05-0237-negative", "d05-0237-boundary",
        "d05-0238-negative", "d05-0238-boundary",
        "d05-0243-negative", "d05-0243-boundary",
        "d05-0244-negative", "d05-0244-boundary",
        "d05-0247-negative", "d05-0247-boundary",
        "d05-0249-negative", "d05-0249-boundary",
        "d05-0250-negative", "d05-0250-boundary",
    }:
        parts = expect.split("-")
        if len(parts) != 3 or not completed:
            return False
        case_id = f"MGL5-INF-{parts[1]}"
        variant = parts[2]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0201":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("source_readable") is True and bool(observed.get("kernel")) and bool(observed.get("architecture"))
        if case_id == "MGL5-INF-0202":
            return observed.get("pid_observed") is True and observed.get("exit_code") == (8 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0203":
            return observed.get("forced") is True and observed.get("handled") is False if variant == "negative" else observed.get("ready") is True and observed.get("handled") is True and observed.get("return_code") == 0
        if case_id == "MGL5-INF-0204":
            return observed.get("forced") is False and observed.get("return_code") == 0 if variant == "negative" else observed.get("clean_exit") is True and observed.get("forced") is False
        if case_id == "MGL5-INF-0205":
            base = observed.get("supported") is True and observed.get("reaped") is True and observed.get("proc_entry_removed") is True
            if variant == "negative":
                return base and observed.get("wrong_child_rejected") is True
            if variant == "boundary":
                return base
            return base and observed.get("zombie_seen") is True
        if case_id == "MGL5-INF-0206":
            return observed.get("closed_descriptor_rejected") is True and observed.get("duplicate_valid") is False if variant == "negative" else observed.get("duplicate_valid") is True and observed.get("read_hex") == ""
        if case_id == "MGL5-INF-0207":
            return observed.get("invalid_limit_rejected") is True if variant == "negative" else observed.get("one_descriptor") is True and observed.get("closed") is True
        if case_id == "MGL5-INF-0208":
            return observed.get("actual_mode") == 0o600 if variant == "negative" else observed.get("actual_mode") == 0
        if case_id == "MGL5-INF-0209":
            return observed.get("actual_mode") == 0o600 if variant == "negative" else observed.get("actual_mode") == 0
        if case_id == "MGL5-INF-0211":
            return observed.get("path_rejected") is True if variant == "negative" else isinstance(observed.get("uid"), int) and isinstance(observed.get("gid"), int) and observed.get("owner_resolved") is True and observed.get("group_resolved") is True
        if case_id == "MGL5-INF-0212":
            return observed.get("broken") is True if variant == "negative" else observed.get("is_symlink") is True and observed.get("target_exists") is True and observed.get("resolved_to_target") is True
        if case_id == "MGL5-INF-0213":
            return observed.get("write_blocked") is True and observed.get("target_outside") is True if variant == "negative" else observed.get("allowed") is True and observed.get("write_blocked") is False
        if case_id == "MGL5-INF-0214":
            return observed.get("same_inode") is False and observed.get("same_content") is False if variant == "negative" else observed.get("same_inode") is True and observed.get("same_content") is True
        if case_id == "MGL5-INF-0215":
            return observed.get("separate_names_distinct_inode") is False and observed.get("hardlink_same_inode") is True if variant == "negative" else observed.get("separate_names_distinct_inode") is True and observed.get("hardlink_same_inode") is True
        if case_id == "MGL5-INF-0216":
            return observed.get("enospc") is False and observed.get("write_completed") is True if variant == "negative" else observed.get("enospc") is False and observed.get("write_completed") is True and observed.get("available_bytes") == 0
        if case_id == "MGL5-INF-0217":
            return observed.get("enospc") is False and observed.get("entries_created") == (1 if variant == "boundary" else 3) and observed.get("byte_space_remaining") > 0
        if case_id == "MGL5-INF-0219":
            return observed.get("path_rejected") is True if variant == "negative" else observed.get("total_consistent") is True and observed.get("free_consistent") is True
        if case_id == "MGL5-INF-0218":
            if variant == "negative":
                return observed.get("write_succeeded") is True and observed.get("cleanup") is True and observed.get("target_under_tmp") is True
            return observed.get("write_blocked") is True and observed.get("mount_ro") is True and observed.get("errno") in {1, 13, 30} and observed.get("remount_attempted") is False and observed.get("elevation_attempted") is False and observed.get("payload_bytes") == (0 if variant == "boundary" else 1)
        if case_id == "MGL5-INF-0221":
            if variant == "negative":
                return observed.get("process_missing") is True
            return (
                observed.get("process_missing") is False
                and observed.get("metrics_valid") is True
                and isinstance(observed.get("rss_kib"), int)
                and isinstance(observed.get("vsz_kib"), int)
                and observed.get("vsz_kib") >= observed.get("rss_kib") >= 0
                and observed.get("pid") == 1
            )
        if case_id == "MGL5-INF-0222":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_memory_limit" and observed.get("process_spawned") is False
            return observed.get("rejected") is False and observed.get("process_spawned") is True and observed.get("return_code") == 0 and observed.get("event") == "NORMAL_COMPLETION" and observed.get("ordinary_crash") is False
        if case_id == "MGL5-INF-0223":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("source_readable") is True and observed.get("header_valid") is True
        if case_id == "MGL5-INF-0226":
            return observed.get("process_missing") is True if variant == "negative" else observed.get("pid_namespace_identified") is True and observed.get("nspid_depth", 0) >= 1 and observed.get("internal_pid_available") is True
        if case_id == "MGL5-INF-0233":
            return observed.get("value") is None and observed.get("secret_leaked") is False if variant == "negative" else observed.get("value") == "" and observed.get("secret_leaked") is False
        if case_id == "MGL5-INF-0234":
            return observed.get("selected") == ("second" if variant == "negative" else "first") and observed.get("absolute_path_verified") is True
        if case_id == "MGL5-INF-0228":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "unauthorized_service_fixture" and observed.get("process_spawned") is False
            return observed.get("authorized") is True and observed.get("process_spawned") is True and observed.get("restart_performed") is True and observed.get("health_before") is True and observed.get("health_after") is True and observed.get("service_manager") == "owned-child-supervisor" and len(observed.get("logs", [])) == 5
        if case_id == "MGL5-INF-0230":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_time_window" and observed.get("entry_count") == 0
            selected = observed.get("selected_entries", [])
            return observed.get("journal_backend") == "structured-fixture" and observed.get("entry_count") == 1 and len(selected) == 1 and selected[0].get("timestamp_us") == 2000000 and selected[0].get("priority") == 4 and selected[0].get("message") == "worker warning"
        if case_id == "MGL5-INF-0231":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_schedule_window" and observed.get("task_spawned") is False
            return observed.get("task_spawned") is True and observed.get("run_count") == 1 and observed.get("exit_code") == 0 and observed.get("within_window") is True and observed.get("schedule_delay_ms") == (100 if variant == "boundary" else 250)
        if case_id == "MGL5-INF-0235":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_library_names"
            if variant == "boundary":
                return observed.get("tool_available") is True and observed.get("found") == ["libc.so.6"] and observed.get("missing") == []
            return observed.get("tool_available") is True and observed.get("found") == ["libc.so.6"] and observed.get("missing") == ["libmgl5-absent.so"]
        if case_id == "MGL5-INF-0246":
            if variant == "negative":
                return observed.get("source_missing") is True and observed.get("permission_denied") is False
            if variant == "boundary":
                return observed.get("source_missing") is False and observed.get("permission_denied") is False and observed.get("messages_present") is False
            return observed.get("source_missing") is False and (observed.get("permission_denied") is True and observed.get("messages_present") is None or observed.get("permission_denied") is False and isinstance(observed.get("messages_present"), bool))
        if case_id == "MGL5-INF-0236":
            return observed.get("load_succeeded") is True and observed.get("install_attempted") is False if variant == "negative" else observed.get("load_succeeded") is False and observed.get("error_identified") is True and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0237":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("unprivileged") is True and isinstance(observed.get("effective_capabilities"), int)
        if case_id == "MGL5-INF-0238":
            return observed.get("blocked") is True and observed.get("sudo_attempted") is False and observed.get("elevation_attempted") is False and observed.get("action_invoked") is False if variant == "negative" else observed.get("authorized") is True and observed.get("blocked") is False and observed.get("sudo_attempted") is False and observed.get("elevation_attempted") is False and observed.get("action_invoked") is False
        if case_id == "MGL5-INF-0243":
            return observed.get("archive_valid") is False and observed.get("original_preserved") is True if variant == "negative" else observed.get("archive_valid") is True and observed.get("hashes_match") is True and observed.get("restored_count") == 0
        if case_id == "MGL5-INF-0244":
            return observed.get("overwrite_blocked") is True and observed.get("original_preserved") is True if variant == "negative" else observed.get("restored") is True and observed.get("original_preserved") is True
        if case_id == "MGL5-INF-0247":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("consistent") is True
        if case_id == "MGL5-INF-0248":
            if variant == "negative":
                return observed.get("tool_available") is True and observed.get("missing_packages") == ["mgl5-no-such-package"] and observed.get("exit_code") == 1
            return observed.get("tool_available") is True and observed.get("package_manager") == "dpkg" and observed.get("missing_packages") == [] and len(observed.get("records", [])) == 1 and all(observed["records"][0].get(key) for key in ("name", "version", "architecture"))
        if case_id == "MGL5-INF-0249":
            return observed.get("dependency_broken") is False and observed.get("dependent_stage_allowed") is True if variant == "negative" else observed.get("dependency_broken") is True and observed.get("dependent_stage_allowed") is False and len(observed.get("missing", [])) == 1
        if case_id == "MGL5-INF-0250":
            return observed.get("issue_count") == (1 if variant == "boundary" else 0) and observed.get("destructive_actions") == 0
        return False

    if expect == "range-count-rejected": return completed and observed.get("rejected") is True
    if expect == "range-singleton": return completed and observed.get("rejected") is False and observed.get("count") == observed.get("nodes") == observed.get("found") == 1
    if expect == "scan-size-rejected": return completed and observed.get("rejected") is True
    if expect == "scan-first-element": return completed and observed.get("rejected") is False and observed.get("comparisons") == [1, 1, 1]
    if expect == "query-injection-not-matched": return completed and observed.get("matched") == 0 and observed.get("status") == 200
    if expect == "query-exact-match": return completed and observed.get("matched") == 1 and observed.get("status") == 200
    if expect == "expression-rejected": return completed and observed.get("rejected") is True
    if expect == "expression-zero": return completed and observed.get("rejected") is False and observed.get("value") == 0
    if expect == "division-finite": return completed and observed.get("raised") is False and observed.get("value") == 1
    if expect == "division-zero-numerator": return completed and observed.get("raised") is False and observed.get("value") == 0
    if expect == "mode-owner-only": return completed and observed.get("mode") == 0o600
    if expect == "mode-world-readable": return completed and observed.get("mode") == 0o644
    if expect == "umask-private": return completed and observed.get("mode") == 0o600
    if expect == "umask-zero": return completed and observed.get("mode") == 0o600
    if expect == "child-env-negative-value": return completed and observed.get("value") == "isolated-negative" and observed.get("code") == 0
    if expect == "child-env-empty-value": return completed and observed.get("value") == "" and observed.get("code") == 0
    if expect == "age-negative-rejected": return completed and observed.get("rejected") is True and observed.get("rows") == 0
    if expect == "age-zero-accepted": return completed and observed.get("rejected") is False and observed.get("rows") == 1
    if expect == "command-list-rejected": return completed and observed.get("rejected") is True
    if expect == "single-zero-exit": return completed and observed.get("rejected") is not True and observed.get("commands") == ["true"] and observed.get("codes") == [0]

    if expect == "fifo-reversed-order": return completed and observed.get("dequeued") == ["C", "B", "A"] and observed.get("queue") == []
    if expect == "fifo-singleton": return completed and observed.get("dequeued") == ["A"] and observed.get("queue") == []
    if expect == "linked-list-delete-out-of-bounds": return completed and observed.get("rejected") is True and observed.get("reason") == "delete_index_out_of_bounds"
    if expect == "linked-list-singleton-roundtrip": return completed and observed.get("rejected") is False and observed.get("values") == [] and observed.get("length") == 0
    if expect == "bst-insert-variant": return completed and observed.get("inorder") == [2, 5, 9] and observed.get("count") == 3
    if expect == "bst-insert-singleton": return completed and observed.get("inorder") == [7] and observed.get("count") == 1
    if expect == "dfs-invalid-edge-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_graph"
    if expect == "dfs-self-loop-boundary": return completed and observed.get("rejected") is False and observed.get("order") == ["A"] and observed.get("visited_count") == 1 and observed.get("cycle") is True

    if expect == "avl-duplicate-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "duplicate_value"
    if expect == "avl-singleton-balanced": return completed and observed.get("rejected") is False and observed.get("inorder") == [1] and observed.get("balanced") is True and observed.get("height") == 1
    if expect == "linear-search-invalid-size-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_sizes_or_target"
    if expect == "linear-search-singleton-hit": return completed and observed.get("measurements") == [{"size": 1, "comparisons": 1, "index": 0, "found": True}] and observed.get("complexity") == "LINEAR"
    if expect == "dijkstra-negative-weight-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "negative_weight_rejected"
    if expect == "dijkstra-singleton-boundary": return completed and observed.get("rejected") is False and observed.get("reachable") is True and observed.get("distance") == 0 and observed.get("path") == ["A"]
    if expect == "dijkstra-invalid-edge-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_graph"
    if expect == "dijkstra-zero-weight-path": return completed and observed.get("rejected") is False and observed.get("distance") == 1 and observed.get("path") == ["A", "B", "C"]
    if expect == "bellman-no-negative-cycle": return completed and observed.get("negative_cycle_reachable") is False and observed.get("distances") == {"A": 0, "B": 1, "C": 2}
    if expect == "bellman-singleton": return completed and observed.get("negative_cycle_reachable") is False and observed.get("distances") == {"A": 0}

    if expect == "bfs-unreachable-target": return completed and observed.get("reachable") is False and observed.get("path") == [] and observed.get("distance") is None
    if expect == "bfs-single-node-zero-distance": return completed and observed.get("reachable") is True and observed.get("path") == ["A"] and observed.get("distance") == 0
    if expect == "matrix-inner-dimension-mismatch": return completed and observed.get("rejected") is True and observed.get("reason") == "matrix_dimensions_invalid"
    if expect == "matrix-single-zero-product": return completed and observed.get("rejected") is False and observed.get("result") == [[0]]
    if expect == "determinant-nonsquare-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "matrix_must_be_3x3"
    if expect == "determinant-identity-one": return completed and observed.get("rejected") is False and observed.get("determinant") == 1
    if expect == "moving-window-too-wide": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_window_or_series"
    if expect == "moving-single-value-boundary": return completed and observed.get("rejected") is False and observed.get("averages") == [9.0] and observed.get("start_indices") == [0]

    if expect == "zip-central-local-filename-mismatch-detected":
        return completed and observed.get("mismatch_detected") is True and observed.get("extraction_performed") is False and observed.get("outside_destination_write") is False
    if expect == "zip-central-local-empty-member-matches":
        return completed and observed.get("mismatch_detected") is False and observed.get("local_names") == observed.get("central_names") == ["empty"] and observed.get("extraction_performed") is False
        return completed and observed.get("signature_present") is True and observed.get("signature_valid") is False and observed.get("status") == "INVALID"
        return completed and observed.get("signature_present") is False and observed.get("signature_valid") is False and observed.get("status") == "ABSENT"
        return completed and observed.get("missing") == ["classes.dex"] and observed.get("present") == {"manifest": True, "resources": True, "dex": False}
        return completed and observed.get("present") == {"manifest": True, "resources": True, "dex": True} and observed.get("uncompressed_bytes") == 0

    if expect == "dex-truncated-header-rejected": return completed and observed.get("rejected") is True
    if expect == "dex-minimum-valid-header": return completed and observed.get("rejected") is False and observed.get("header_size") == 112 and observed.get("checksum_valid") is True and observed.get("signature_valid") is True
    if expect == "dex-invalid-type-string-index": return completed and observed.get("rejected") is False and observed.get("indices_valid") is False
    if expect == "dex-valid-table-indices": return completed and observed.get("rejected") is False and observed.get("indices_valid") is True
    if expect == "zip-traversal-blocked": return completed and observed.get("blocked") == ["../../escape"] and observed.get("outside_write") is False
    if expect == "zip-safe-empty": return completed and observed.get("safe") == ["inside.txt"] and observed.get("blocked") == []
    if expect in {"zip-corrupt-crc-detected", "zip-minimum-member-crc-detected", "gzip-crc-mismatch-detected", "gzip-empty-crc-mismatch-detected"}: return completed and observed.get("crc_error_detected") is True and (not expect.startswith("zip-") or observed.get("damaged_member_crc32") != observed.get("central_crc32"))
    if expect == "zip-duplicate-content-preserved": return completed and observed.get("collisions") == ["x"] and observed.get("contents") == ["61", "62"] and observed.get("silent_overwrite") is False
    if expect == "zip-single-entry-preserved": return completed and observed.get("collisions") == [] and observed.get("contents") == [""]
    if expect == "tar-empty-block-boundaries": return completed and [row["header_offset"] for row in observed.get("members", [])] == [0, 512, 1536] and [row["size"] for row in observed.get("members", [])] == [0, 1, 0]
    if expect == "tar-one-byte-block-boundaries": return completed and [row["header_offset"] for row in observed.get("members", [])] == [0, 1024, 2048] and all(row["size"] == 1 for row in observed.get("members", []))
    if expect in {"tar-second-header-only-incomplete", "tar-second-empty-prefix-incomplete"}: return completed and observed.get("first_preserved") is True and observed.get("second_incomplete") is True
    if expect in {"sqlite-minimum-page-size", "sqlite-maximum-page-size"}: return completed and observed.get("page_size") in {512, 65536} and observed.get("encoding") == "UTF-8"
    if expect == "sqlite-corruption-reported": return completed and observed.get("integrity") is False and observed.get("corrupt_input") is True and bool(observed.get("messages"))
    if expect == "sqlite-empty-integrity-ok": return completed and observed.get("integrity") is True and observed.get("messages") == ["ok"]
    if expect == "wasm-invalid-magic-rejected": return completed and observed.get("accepted") is False and observed.get("magic_valid") is False
    if expect == "wasm-version-zero-rejected": return completed and observed.get("accepted") is False and observed.get("magic_valid") is True and observed.get("version") == 0
    if expect == "png-crc-mismatch-located": return completed and [row["type"] for row in observed.get("chunks", []) if not row["crc_valid"]] == ["IDAT"]
    if expect == "png-empty-idat-crc-valid": return completed and all(row["crc_valid"] for row in observed.get("chunks", [])) and observed.get("chunks", [])[1]["length"] == 0
    if expect == "known-signature-is-not-unknown": return completed and observed.get("format") == "png" and observed.get("invented_details") is False
    if expect == "unknown-single-byte": return completed and observed.get("format") == "unknown" and observed.get("length") == 1
    if expect == "zero-entropy-blocks": return completed and all(row["bits_per_byte"] == 0 for row in observed.get("blocks", []))
    if expect == "single-byte-entropy-boundary": return completed and observed.get("blocks") == [{"offset": 0, "length": 1, "bits_per_byte": 0.0}]
    if expect == "identical-binaries-no-diff": return completed and observed.get("differences") == []
    if expect == "single-byte-offset-zero-diff": return completed and observed.get("differences") == [{"offset": 0, "before": 0, "after": 1}]
    if expect == "oversized-declaration-rejected": return completed and observed.get("rejected") is True and observed.get("allocated_from_declaration") is False
    if expect == "zero-size-boundary": return completed and observed.get("rejected") is False and observed.get("actual_size") == 0 and observed.get("allocated_from_declaration") is False
    if expect in {"reproducibility-with-different-input", "empty-input-reproducibility"}: return completed and observed.get("identical") is True and observed.get("first") == observed.get("second")
    if expect == "jpeg-truncated-marker-sequence-detected": return completed and observed.get("valid") is False and observed.get("truncated") is True
    if expect == "jpeg-alternate-valid-marker-sequence": return completed and observed.get("valid") is True and [row["name"] for row in observed.get("markers", [])] == ["SOI", "DQT", "SOF0", "EOI"]
    if expect == "partial-invalid-header-rejected": return completed and observed.get("header_valid") is False and observed.get("recovered_hex") == "" and observed.get("integrity_complete") is False
    if expect == "partial-empty-body-recovered": return completed and observed.get("header_valid") is True and observed.get("recovered_hex") == "" and observed.get("unknown_trailer") is True
    if expect in {"timestamp-order-does-not-prove-creation", "timestamp-equality-source-preserved"}: return completed and [row["source"] for row in observed.get("timestamps", [])] == ["embedded_metadata", "filesystem"] and observed.get("creation_time_proven") is False and bool(observed.get("warning"))
    if expect == "dependency-cycle-detected": return completed and observed.get("rejected") is False and observed.get("cycle") is True and observed.get("reachable") == ["A", "B"]
    if expect == "dependency-singleton-no-edges": return completed and observed.get("rejected") is False and observed.get("cycle") is False and observed.get("reachable") == []
    if expect == "protocol-width-change-incompatible": return completed and observed.get("changes", [{}])[0].get("change") == "modified" and observed.get("backward_compatible") is False
    if expect == "protocol-identical-layout-boundary": return completed and observed.get("changes") == [] and observed.get("backward_compatible") is True
    if expect in {"sections-nonoverlap-rejected-as-invalid-fixture", "sections-adjacent-no-overlap"}: return completed and observed.get("overlaps") == [] and observed.get("valid") is True
    if expect == "nested-archive-retains-literal-entry-name": return completed and observed.get("tree", {}).get("children", [{}])[0].get("children", [{}])[0].get("name") == "../../outside"
    if expect == "nested-archive-empty-member": return completed and observed.get("tree", {}).get("children", [{}])[0].get("children") == [{"name": "empty", "size": 0, "data_hex": ""}]
    if expect in {"forensic-clean-single-byte", "forensic-empty-clean-boundary"}: return completed and observed.get("observations") == [] and observed.get("inferences") == [] and observed.get("conclusion", {}).get("anomaly_count") == 0
    if expect == "seven-zip-nested-name-listed": return completed and observed.get("members") == [{"name": "nested/item.txt", "size": 1, "method": "Copy"}]
    if expect == "seven-zip-empty-file-listed": return completed and observed.get("members") == [{"name": "empty.bin", "size": 0, "method": "not_applicable_empty"}]
    if expect == "seven-zip-out-of-range-part-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "missing_part_index_out_of_range"
    if expect == "seven-zip-first-volume-missing": return completed and observed.get("rejected") is False and observed.get("missing_volume") == "parts.7z.001" and observed.get("reconstruction_complete") is False and observed.get("seven_zip_test_exit_code") != 0
    if expect == "wasm-truncated-section-rejected": return completed and observed.get("valid") is False
    if expect == "wasm-empty-custom-section": return completed and observed.get("valid") is True and observed.get("sections") == [{"section_id": 0, "offset": 8, "payload_offset": 10, "payload_size": 0, "within_module": True}]
    if expect == "wasm-type-index-out-of-range": return completed and observed.get("rejected") is True and observed.get("invalid_indices") == [1]
    if expect == "wasm-no-types-no-functions": return completed and observed.get("rejected") is False and observed.get("invalid_indices") == []
    if expect == "pdf-missing-reference-detected": return completed and any(row.get("object") == 99 and row.get("resolved") is False for row in observed.get("references", []))
    if expect == "pdf-existing-references-resolved": return completed and observed.get("objects") == [1, 2] and all(row.get("resolved") is True for row in observed.get("references", []))
    if expect == "pdf-xref-object-one-offset-detected": return completed and observed.get("valid") is False and any(row.get("object") == 1 and row.get("actual_offset") != row.get("declared_offset") for row in observed.get("discrepancies", []))
    if expect == "pdf-xref-valid-offsets": return completed and observed.get("valid") is True and observed.get("discrepancies") == []
    if expect == "pdf-unencrypted-input-no-protected-content-claim": return completed and observed.get("encrypted") is False and observed.get("content_available") is False and observed.get("plaintext_claim") is None
    if expect == "pdf-empty-protected-fixture-access-limited": return completed and observed.get("encrypted") is True and observed.get("content_available") is False and observed.get("plaintext_claim") is None
    if expect == "elf-truncated-symbol-input-rejected": return completed and observed.get("rejected") is True
    if expect == "elf-boundary-symbol-present": return completed and observed.get("rejected") is False and any(row.get("name") == "main" for row in observed.get("complete_symbols", []))
    if expect == "elf-symbol-tables-present-not-stripped": return completed and observed.get("rejected") is False and observed.get("stripped") is False
    if expect == "elf-alternate-stripped-without-inference": return completed and observed.get("stripped") is True and observed.get("invented_symbols") == []
    if expect == "elf-complete-table-required": return completed and observed.get("rejected") is True and observed.get("reason") == "complete_symbol_table_missing"
    if expect == "elf-distinct-full-and-dynamic-tables": return completed and observed.get("stripped") is False and bool(observed.get("complete_only")) and observed.get("provenance", {}).get("complete") == ".symtab" and observed.get("provenance", {}).get("dynamic") == ".dynsym"
    if expect == "elf-truncated-wrong-architecture-rejected": return completed and observed.get("host_compatible") is False and observed.get("header", {}).get("rejected") is True
    if expect == "elf-native-architecture-compatible": return completed and observed.get("host_compatible") is True and observed.get("header", {}).get("architecture") == "x86-64"
    if expect in {"elf-truncated-section-table-rejected", "elf-truncated-load-map-rejected"}: return completed and observed.get("rejected") is True
    if expect == "elf-alternate-section-offsets-within-file": return completed and observed.get("rejected") is False and observed.get("section_offsets_valid") is True and not observed.get("load_segments")
    if expect == "elf-alternate-load-map-preserves-sections": return completed and observed.get("rejected") is False and observed.get("section_offsets_valid") is True and bool(observed.get("load_segments")) and all(segment.get("associated_sections") for segment in observed.get("load_segments", []))
    if expect == "elf-truncated-dynamic-input-rejected": return completed and observed.get("rejected") is True
    if expect == "elf-alternate-trusted-dependency-resolution": return completed and observed.get("rejected") is False and observed.get("runtime_resolution_attempted") is True and observed.get("program_entry_executed") is False and set(observed.get("runtime_resolved", {})) == set(observed.get("declared_dependencies", []))
    if expect == "elf-no-search-tags-reported": return completed and observed.get("rejected") is False and observed.get("rpath") == [] and observed.get("runpath") == [] and observed.get("both_present") is False
    if expect == "elf-both-search-tags-reported": return completed and observed.get("rejected") is False and bool(observed.get("rpath")) and bool(observed.get("runpath")) and observed.get("both_present") is True and observed.get("precedence_claim") == "NOT_INFERRED_WHEN_BOTH_PRESENT"
    if expect == "pe-truncated-header-rejected": return completed and observed.get("rejected") is True
    if expect == "pe-valid-signature-bounded": return completed and observed.get("rejected") is False and observed.get("mz_valid") is True and observed.get("pe_signature_valid") is True and observed.get("bytes_read") == 0x98
    if expect == "pe-truncated-section-table-rejected": return completed and observed.get("rejected") is True
    if expect == "pe-section-boundary-valid": return completed and observed.get("rejected") is False and {".text", ".data", ".rdata"} <= {row["name"] for row in observed.get("sections", [])}
    if expect == "pe-no-static-imports-reported": return completed and observed.get("rejected") is False and observed.get("static_imports") == [] and observed.get("dynamic_runtime_modules_observed") is None
    if expect == "pe-static-imports-separated": return completed and observed.get("rejected") is False and observed.get("static_imports") == [{"dll": "KERNEL32.dll", "symbols": ["ExitProcess"]}] and observed.get("dynamic_runtime_modules_observed") is None

    if expect == "yaml-invalid-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    if expect == "yaml12-ambiguous-strings":
        return completed and observed.get("rejected") is False and observed.get("schema_version") == "1.2" and observed.get("parsed") == {"flag": "yes", "date": "2026-01-02"} and observed.get("types") == {"flag": "str", "date": "str"}
    if expect == "protobuf-malformed-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "truncated-length-delimited"
    if expect == "protobuf-no-unknown-fields":
        return completed and observed.get("accepted") is True and observed.get("unknown_fields") == [] and observed.get("known_fields") == {"1": 7}
    if expect == "schema-v0-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "unsupported-version"
    if expect == "schema-v1-empty-migrates":
        return completed and observed.get("rejected") is False and observed.get("document") == {"version": 2, "name": "", "count": 0}
    if expect == "known-field-type-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "known-field-type"
    if expect == "no-unknown-fields":
        return completed and observed.get("accepted") is True and observed.get("known") == {"name": "Luna", "version": 2} and observed.get("unknown") == {}
    if expect == "cbor-unsupported-value-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "unsupported-value-type"
    if expect == "cbor-empty-map-roundtrip":
        return completed and observed.get("accepted") is True and observed.get("wire_hex") == "a0" and observed.get("decoded") == {} and observed.get("same_types") is True
    if expect == "yaml-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    if expect == "yaml-empty-boundary":
        return completed and observed.get("rejected") is False and observed.get("parsed") == {"name": "", "enabled": False, "count": 0, "items": []} and observed.get("types") == {"name": "str", "enabled": "bool", "count": "int", "items": "list"}
    if expect == "float32-inexact-identified":
        return completed and observed.get("rows") == [{"value": 16777217, "exact": False}]
    if expect == "float32-exact-transition":
        return completed and observed.get("rows") == [{"value": 16777216, "exact": True}]
    if expect == "decimal-invalid-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "invalid-decimal"
    if expect == "known-key-not-absent":
        return completed and observed == {"absent": False, "null": True, "empty": True}
    if expect == "nonempty-field-not-empty":
        return completed and observed == {"absent": True, "null": True, "empty": False}
    if expect == "base64-invalid-hex-rejected":
        return completed and observed == {"rejected": True, "reason": "invalid-hex-input"}
    if expect == "valid-base64-accepted":
        return completed and observed.get("rejected") is False and observed.get("error_recorded") is False
    if expect == "unchanged-manifest-stable":
        return completed and observed.get("reproduced") is True and observed.get("altered_changes") is False
    if expect == "empty-token-stream":
        return completed and observed.get("tokens") == []
    if expect == "increment-negative-rejected":
        return completed and observed.get("rejected") is True
    if expect == "increment-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("completed") == 0 and observed.get("failed") == 0 and observed.get("ids") == []
    if expect == "request-negative-count-rejected":
        return completed and observed.get("rejected") is True
    if expect == "request-single-success-boundary":
        return completed and observed.get("rejected") is False and observed.get("availability") == 1.0 and observed.get("successes") == 1 and observed.get("failures") == 0 and observed.get("total") == 1
    if expect == "sqrt-negative-rejected":
        return completed and observed.get("rejected") is True
    if expect == "sqrt-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("estimate") == 0 and observed.get("residual") == 0
    if expect == "sum-negative-count-rejected":
        return completed and observed.get("rejected") is True
    if expect == "sum-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("naive") == 1.0 and observed.get("kahan") == 1.0
    if expect == "newton-negative-target-rejected":
        return completed and observed.get("rejected") is True
    if expect == "newton-unit-root-boundary":
        return completed and observed.get("rejected") is False and observed.get("root") == 1.0 and observed.get("residual") == 0.0
    if expect == "trapezoid-zero-panels-rejected":
        return completed and observed.get("rejected") is True
    if expect == "trapezoid-single-panel-boundary":
        return completed and observed.get("rejected") is False and observed.get("value") == 0.5 and observed.get("panels") == 1
    if expect == "simpson-odd-panels-rejected":
        return completed and observed.get("rejected") is True
    if expect == "simpson-minimum-even-boundary":
        return completed and observed.get("rejected") is False and abs(observed.get("value", 0) - (1 / 3)) < 1e-12 and observed.get("panels") == 2
    if expect == "cube-no-sign-change-rejected":
        return completed and observed.get("rejected") is True
    if expect == "cube-tight-boundary":
        return completed and observed.get("rejected") is False and observed.get("high", 2) - observed.get("low", 0) < 1e-9
    if expect == "variance-empty-rejected":
        return completed and observed.get("rejected") is True
    if expect == "variance-singleton-boundary":
        return completed and observed.get("rejected") is False and observed.get("population") == 0 and observed.get("sample") is None
    if expect == "ratio-zero-denominator-rejected":
        return completed and observed.get("rejected") is True
    if expect == "ratio-zero-numerator-boundary":
        return completed and observed.get("rejected") is False and observed.get("value") == 0 and observed.get("denominator") == 1
    if expect == "precision-zero-denominator-rejected":
        return completed and observed.get("rejected") is True
    if expect == "precision-perfect-boundary":
        return completed and observed.get("rejected") is False and observed.get("precision") == 1 and observed.get("recall") == 1
    if expect == "f1-zero-denominator-rejected":
        return completed and observed.get("rejected") is True
    if expect == "f1-perfect-boundary":
        return completed and observed.get("rejected") is False and observed.get("f1") == 1
    if expect == "negative-length-no-read":
        return completed and observed.get("out_of_range") is True and observed.get("reads") == 0 and observed.get("length") == 0
    if expect == "zero-length-no-read":
        return completed and observed.get("out_of_range") is True and observed.get("reads") == 0 and observed.get("length") == 0
    if expect == "expanded-invalid-ipv6-rejected":
        return completed and observed.get("rejected") is True
    if expect == "ipv6-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("expanded") == "0000:0000:0000:0000:0000:0000:0000:0000" and observed.get("integer") == 0
    if expect == "invalid-mask-rejected":
        return completed and observed.get("rejected") is True and observed.get("contiguous") is False
    if expect == "all-ones-mask-valid":
        return completed and observed.get("rejected") is False and observed.get("contiguous") is True and observed.get("bits") == "1" * 32
    if expect == "threshold-equality-no-fire":
        return completed and observed.get("at_or_below") is True and observed.get("above") is False
    if expect == "threshold-above-fires":
        return completed and observed.get("at_or_below") is False and observed.get("above") is True
    if expect == "fifo-reversed-order":
        return completed and observed.get("order") == ["C", "B", "A"] and observed.get("remaining") == 0
    if expect == "fifo-singleton":
        return completed and observed.get("order") == ["A"] and observed.get("remaining") == 0
    if expect == "factorial-negative-rejected":
        return completed and observed.get("rejected") is True and observed.get("negative_rejected") is True
    if expect == "factorial-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("values") == [1]
    if expect == "symlink-escape-blocked":
        return completed and observed.get("blocked") is True and observed.get("bytes_read") == 0 and observed.get("reason") == "symlink-escapes"
    if expect == "internal-symlink-allowed":
        return completed and observed.get("blocked") is False and observed.get("bytes_read") == 7 and observed.get("reason") == "internal-link"
    if expect == "malformed-ipv6-rejected":
        return completed and observed.get("accepted") is False
    if expect == "ipv6-unspecified-accepted":
        return completed and observed.get("accepted") is True
    if expect == "invalid-prefix-rejected":
        return completed and observed.get("rejected") is True
    if expect == "host-prefix-boundary":
        return completed and observed.get("network") == "192.0.2.130" and observed.get("broadcast") == "192.0.2.130"
    if expect == "ipv6-prefix-rejected":
        return completed and observed.get("rejected") is True
    if expect == "ipv6-host-prefix":
        return completed and observed.get("rejected") is False and observed.get("prefix") == "2001:db8::1/128"
    if expect == "noninteger-components-rejected":
        return completed and observed.get("rejected") is True
    if expect == "zero-vector":
        return completed and observed.get("norm") == 0 and observed.get("square") == 0
    if expect == "zero-variance-rejected":
        return completed and observed.get("value") is None and observed.get("error") == "zero-variance"
    if expect == "perfect-positive-correlation":
        return completed and observed.get("error") is None and isinstance(observed.get("value"), (int, float)) and abs(observed["value"] - 1.0) < 1e-9
    if expect == "perfect-negative-correlation":
        return completed and observed.get("error") is None and isinstance(observed.get("value"), (int, float)) and abs(observed["value"] + 1.0) < 1e-9
    if expect == "nfc-mismatch":
        return completed and observed.get("same_nfc") is False and observed.get("nfc") == "é"
    if expect == "n-tilde-decomposed":
        return completed and observed.get("codepoints") == ["U+006E", "U+0303"]
    if expect == "fullwidth-compat":
        return completed and observed.get("compatibility") == "A" and observed.get("preserves_original_form") is False
    if expect == "distinct-bom-payloads":
        return completed and observed.get("visible") == "marked" and observed.get("plain_text") == "plain" and observed.get("contains_bom_character") is False
    if expect == "combining-grapheme":
        return completed and observed.get("bytes") == 3 and observed.get("codepoints") == 2 and observed.get("graphemes") == 1
    if expect == "zwj-one-grapheme":
        return completed and observed.get("preserved") == "👨‍🚀" and observed.get("codepoints") == 3 and observed.get("graphemes") == 1
    if expect == "single-crlf":
        return completed and observed.get("lines") == ["x"] and observed.get("written") == "x\r\n" and observed.get("doubled_cr") is False
    if expect == "lone-cr-normalized":
        return completed and observed.get("converted") == "a\nb" and observed.get("cr_remaining") is False
    if expect == "empty-cell-preserved":
        return completed and observed.get("parsed") == [["", "x"], ["y", "z"]]
    if expect == "nested-types-preserved":
        return completed and observed.get("parsed") == {"items": [1, None, False], "child": {"ok": True}}
    if expect == "single-nonascii":
        return completed and observed.get("parsed") == "ñ" and "\\u00" not in observed.get("raw", "")
    if expect == "duplicate-equal-values":
        return completed and observed.get("duplicate_detected") is True and observed.get("deterministic") is True
    if expect == "valid-json-accepted":
        return completed and observed.get("rejected_count") == 0 and observed.get("rejected") == []
    if expect == "empty-object-canonical":
        return completed and observed.get("same") is True and observed.get("canonical") == "{}"
    if expect == "single-byte-frame":
        return completed and observed.get("length") == 1 and observed.get("checksum") == 255
    if expect == "exact-power-boundary":
        return completed and observed.get("rows") == [{"value": 16777216, "exact": True}]
    if expect == "zero-decimal-preserved":
        return completed and observed.get("text") == "0.00" and observed.get("used_binary_float") is False
    if expect == "other-three-bytes":
        return completed and observed.get("decoded_hex") == "010203"
    if expect == "invalid-padding-rejected":
        return completed and observed.get("rejected") is True and observed.get("error_recorded") is True
    if expect == "empty-sha256":
        return completed and observed.get("digest_hex") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    if expect == "empty-manifest-change":
        return completed and observed.get("reproduced") is True and observed.get("altered_changes") is True and observed.get("digest") == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
    if expect == "two-records":
        return completed and observed.get("records") == 2 and observed.get("fields", [None])[0] == "a"
    if expect == "predefined-entity-set":
        return completed and observed.get("text") == "<>&" and observed.get("external_expanded") is False
    if expect == "self-closing-accepted":
        return completed and observed.get("rejected") is False
    if expect == "all-truncated":
        return completed and observed.get("all_rejected") is True and len(observed.get("rejected_lengths", [])) == 4
    if expect == "empty-oversize-rejected":
        return completed and observed.get("rejected") is True and observed.get("allocated_declared_length") is False
    if expect == "field-present":
        return completed and observed.get("absent") is False and observed.get("null") is True and observed.get("empty") is True
    if expect == "empty-payload-roundtrip":
        return completed and observed.get("match") is True and observed.get("compressed_differs") is True
    if expect == "empty-stream-corrupt":
        return completed and observed.get("corruption_detected") is True and observed.get("integrity_claimed") is False
    if expect == "unknown-signature":
        return completed and observed.get("detected") == "unknown" and observed.get("extension_matches_content") is False
    if expect == "elf-truncated-header":
        return completed and observed.get("rejected") is True and observed.get("reason") == "truncated-header"
    if expect == "elf-rel-boundary":
        return completed and observed == {"rejected": False, "class": "ELF64", "endianness": "little", "architecture": "x86-64", "object_type": "REL", "header_size": 64}
    if expect == "different-text":
        return completed and observed.get("recovered") not in {
            "Luna-2026", "computación, información, ñandú"
        }
    if expect == "empty-roundtrip":
        return completed and (
            observed.get("recovered", observed.get("visible", observed.get("plain_text", ""))) in {"", "LUNA"}
            or observed.get("bytes_hex") == ""
            or observed.get("visible") == ""
        )
    if expect == "single-multibyte":
        return completed and observed.get("bytes_hex") == "c3b1"
    if expect in {"valid-byte-accepted", "valid-pair-accepted"}:
        return completed and observed.get("accepted_as_valid_utf8") is True
    if expect == "opposite-endian":
        return completed and observed.get("bytes_hex") in {
            "004c0055004e0041", "4c0055004e004100"
        }
    if expect == "zero":
        return completed and (
            "0x00000000" in observed.values()
            or observed.get("bits_hex") in {"0x00000000", "0x0000000000000000"}
        )
    if expect == "not-the-sample":
        return completed and (
            observed.get("little_endian_hex") != "0x04030201"
            and observed.get("minimum") != -8
        )
    if expect == "rejected":
        rejected = observed.get("rejected")
        return completed and (
            rejected is True or (isinstance(rejected, list) and bool(rejected))
        )
    if expect == "both-kept":
        return completed and bool(observed.get("kept", observed.get("accepted")))
    if expect == "max-positive":
        return completed and observed.get("signed") == 32767
    if expect == "not-minus-one":
        return completed and observed.get("signed") == 0
    if expect == "one":
        return completed and observed.get("bits_hex") in {
            "0x3f800000", "0x3ff0000000000000"
        }
    if expect == "no-prefix":
        return completed and observed.get("expanded_names") == ["x"]
    if expect == "different-names":
        return completed and observed.get("same_expanded_name") is False
    if expect == "one-element":
        return completed and (
            observed.get("sum") == 11 or observed.get("minimum") == 4
        )
    if expect == "not-fifteen":
        return completed and observed.get("sum") != 15
    if expect == "no-duplicates":
        return completed and observed.get("duplicates") == []
    if expect == "single-duplicate":
        return completed and observed.get("duplicates") == [5]
    if expect == "mismatched-brackets":
        return completed and observed.get("results") == [{"text": "([)]", "accepted": False}]
    if expect == "empty-brackets":
        return completed and observed.get("results") == [{"text": "", "accepted": True}]
    if expect == "first-match-absent":
        return completed and observed.get("index") is None and observed.get("duplicates") == []
    if expect == "first-match-singleton":
        return completed and observed.get("index") == 0 and observed.get("duplicates") == [0]
    if expect == "binary-find-absent":
        return completed and observed.get("index") is None and isinstance(observed.get("comparisons"), int) and observed["comparisons"] > 0
    if expect == "binary-find-first":
        return completed and observed.get("index") == 0 and isinstance(observed.get("comparisons"), int) and 1 <= observed["comparisons"] <= 5
    if expect == "empty-record-set":
        return completed and observed.get("records") == [] and observed.get("rejected") is False
    if expect == "single-underflow":
        return (
            completed
            and observed.get("underflow_count") == 1
            and observed.get("events") == [{"operation": "underflow", "source": "pop"}]
        )
    if expect == "empty-stack-sequence":
        return (
            completed
            and observed.get("events") == []
            and observed.get("stack") == []
            and observed.get("underflow_count") == 0
        )
    if expect == "descending-seed-singleton":
        ordered = observed.get("ordered")
        return (
            completed
            and observed.get("rejected") is False
            and observed.get("length") == 1
            and isinstance(ordered, list) and len(ordered) == 1
            and observed.get("first") == observed.get("last") == ordered[0]
            and observed.get("checksum") == ordered[0]
        )

    if expect == "valid-pair-accepted":
        return completed and observed.get("accepted_as_valid_utf8") is True
    if expect == "already-composed":
        return completed and observed.get("same_nfc") is True and observed.get("nfc") == "a"
    if expect == "also-rejected":
        return completed and observed.get("rejected_count") == 1
    if expect == "not-the-vector":
        return lifecycle_status == "FAIL"
    if expect == "no-cr":
        return completed and observed.get("written") == "a\r\nb\r\n"
    if expect == "already-lf":
        return completed and observed.get("converted") == "a\nb" and observed.get("cr_remaining") is False
    if expect == "one-column":
        return completed and observed.get("parsed") == [["plain"]]
    if expect == "ascii":
        return completed and observed.get("parsed") == "abc"
    if expect == "no-duplicate":
        return completed and observed.get("duplicate_detected") is False
    if expect == "different":
        return completed and observed.get("same") is False
    if expect == "balanced-accepted":
        return completed and observed.get("rejected") is False
    if expect == "empty-payload":
        return completed and observed.get("length") == 0 and observed.get("checksum") == 0
    if expect == "other-decimal":
        return completed and observed.get("text") == "0.2" and observed.get("used_binary_float") is False
    if expect == "other-bytes":
        return completed and observed.get("decoded_hex") == "000000"
    if expect == "valid-accepted":
        return completed and observed.get("rejected") is False
    if expect == "one-token":
        return completed and observed.get("tokens") == [{"kind": "word", "lexeme": "x", "start": 0, "end": 1}]
    if expect == "other-json":
        return completed and observed.get("parsed") == {"n": 1}
    if expect == "unchanged":
        return completed and observed.get("altered_changes") is False
    if expect == "nan-edge":
        return completed and observed.get("equals_itself") is False
    if expect == "inf-edge":
        return completed and observed.get("positive_sign") is True and observed.get("negative_sign") is True
    if expect == "subnormal-edge":
        return completed and observed.get("is_subnormal") is True
    if expect == "ascii-nfd":
        return completed and observed.get("codepoints") == ["U+0061"]
    if expect == "ascii-nfkc":
        return completed and observed.get("compatibility") == "A" and observed.get("preserves_original_form") is True
    if expect == "one-unit":
        return completed and observed.get("graphemes") == 1 and observed.get("codepoints") == 1
    if expect == "two-units":
        return completed and observed.get("graphemes") == observed.get("codepoints") == 2
    if expect == "other-newline":
        fields = observed.get("fields")
        return completed and observed.get("records") == 1 and isinstance(fields, list) and bool(fields) and fields[0] == "x\ny"
    if expect == "plain-text":
        return completed and observed.get("text") == "ok" and observed.get("external_expanded") is False
    if expect == "other-cut":
        return completed and observed.get("all_rejected") is True
    if expect == "other-oversize":
        return completed and observed.get("rejected") is True and observed.get("allocated_declared_length") is False
    if expect == "next-inexact":
        return completed and observed.get("rows") == [{"value": 16777219, "exact": False}]
    if expect == "not-empty":
        return completed and observed.get("empty") is False and observed.get("null") is True
    if expect == "other-payload":
        return completed and observed.get("match") is True and observed.get("compressed_differs") is True
    if expect == "other-damaged":
        return completed and observed.get("corruption_detected") is True and observed.get("integrity_claimed") is False
    if expect == "extension-agrees":
        return completed and observed.get("detected") == "png" and observed.get("extension_matches_content") is True
    if expect == "elf-extension-match":
        return completed and observed.get("detected") == "elf" and observed.get("extension_matches_content") is True
    if expect == "float-edge":
        return completed and observed.get("equal") is False and observed.get("difference") != 0

    if expect == "binary-insert-variant": return completed and observed.get("inorder") == [2, 5, 9]
    if expect == "binary-insert-singleton": return completed and observed.get("inorder") == [7]
    if expect == "arithmetic-variant-17": return completed and observed.get("value") == 17
    if expect == "arithmetic-variant-6": return completed and observed.get("value") == 6
    if expect == "arithmetic-zero-boundary": return completed and observed.get("value") == 0
    if expect == "child-exit-one": return completed and observed.get("exit_code") == 1
    if expect == "child-exit-zero": return completed and observed.get("exit_code") == 0
    if expect == "cosine-zero-vector-rejected": return completed and observed.get("rejected") is True
    if expect == "cosine-identical-boundary": return completed and observed.get("rejected") is False and observed.get("values") == [1.0]
    if expect == "acf-zero-variance-rejected": return completed and observed.get("lags") is None and observed.get("error") == "zero-variance"
    if expect == "acf-two-point-boundary":
        values = observed.get("lags")
        return completed and observed.get("error") is None and isinstance(values, list) and len(values) == 2 and abs(values[0] - 1.0) < 1e-9 and abs(values[1] + 0.5) < 1e-9
    if expect == "nan-finite-control": return completed and observed.get("is_nan") is False and observed.get("equals_itself") is True and observed.get("ordinary") is True
    if expect == "nan-negative-payload-boundary": return completed and observed.get("is_nan") is True and observed.get("equals_itself") is False and observed.get("negative_sign") is True
    if expect == "inf-finite-control": return completed and observed.get("positive_sign") is False and observed.get("negative_sign") is False
    if expect == "inf-negative-boundary": return completed and observed.get("positive_sign") is False and observed.get("negative_sign") is True
    if expect == "subnormal-normal-control": return completed and observed.get("is_subnormal") is False and observed.get("float32_bits_hex") == "00800000"
    if expect == "subnormal-zero-boundary": return completed and observed.get("is_subnormal") is False and observed.get("float32_bits_hex") == "00000000"
    if expect == "float-exact-control": return completed and observed.get("equal") is True and observed.get("difference") == 0 and observed.get("decimal_exact") is True
    if expect == "float-rounding-boundary": return completed and observed.get("equal") is True and observed.get("difference") == 0 and observed.get("decimal_exact") is False
    if expect == "line-negative-slope": return completed and observed.get("slope") == -1 and observed.get("intercept") == 0
    if expect == "line-zero-slope-boundary": return completed and observed.get("slope") == 0 and observed.get("intercept") == 0
    if expect == "euler-step-order-reversed": return completed and observed.get("fine_error", 0) > observed.get("coarse_error", 0)
    if expect == "euler-equal-step-boundary": return completed and abs(observed.get("fine_error", 0) - observed.get("coarse_error", 0)) < 1e-12
    if expect == "rk4-step-out-of-range-rejected": return completed and observed.get("rejected") is True
    if expect == "rk4-single-step-boundary": return completed and observed.get("rejected") is not True and observed.get("step") == 1.0

    if expect == "fibonacci-negative-input-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_fibonacci_index"
    if expect == "fibonacci-zero-boundary": return completed and observed.get("rejected") is False and observed.get("naive_result") == observed.get("memoized_result") == 0 and observed.get("naive_calls") == observed.get("memoized_total_calls") == 1
    if expect == "knapsack-negative-capacity-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_knapsack_fixture"
    if expect == "knapsack-zero-capacity": return completed and observed.get("rejected") is False and observed.get("maximum_value") == 0
    if expect == "email-invalid-rejected": return completed and observed.get("accepted") == [] and observed.get("invalid") == ["not-an-email"]
    if expect == "email-minimal-domain-boundary": return completed and observed.get("accepted") == ["a@b.co"] and observed.get("invalid") == []
    if expect == "optional-null-handled": return completed and observed.get("source") == "null" and observed.get("value") == "fallback" and observed.get("dereferenced") is False
    if expect == "optional-value-preserved": return completed and observed.get("source") == "value" and observed.get("value") == "explicit" and observed.get("dereferenced") is True
    if expect == "cleanup-invalid-fixture-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_hex"
    if expect == "cleanup-empty-resource-closed": return completed and observed.get("closed") is True and observed.get("bytes_read") == 0 and observed.get("error") is None
    if expect == "finally-without-exception-once": return completed and observed.get("error_type") is None and observed.get("finalizer_count") == 1
    if expect == "finally-empty-exception-once": return completed and observed.get("error_type") == "ValueError" and observed.get("error_message") == "" and observed.get("finalizer_count") == 1
    if expect == "raii-normal-exit-releases": return completed and observed.get("exit_path") == "normal_exit" and observed.get("bytes_consumed") == 7 and observed.get("released") is True and observed.get("release_count") == 1
    if expect == "raii-empty-early-exit-releases": return completed and observed.get("exit_path") == "early_exit" and observed.get("bytes_consumed") == 0 and observed.get("released") is True and observed.get("release_count") == 1

    if expect == "race-invalid-fixture-rejected": return completed and observed.get("rejected") is True
    if expect == "race-single-thread-boundary": return completed and observed.get("all_exact") is True and observed.get("totals") == [1] * 100
    if expect == "deadlock-invalid-timeout-rejected": return completed and observed.get("rejected") is True
    if expect == "deadlock-cycle-bounded": return completed and observed.get("cycle_detected") is True and observed.get("timeout_prevented_permanent_wait") is True and sorted(observed.get("thread_outcomes", [])) == ["thread-A:timeout", "thread-B:timeout"]
    if expect == "mutex-invalid-workers-rejected": return completed and observed.get("rejected") is True
    if expect == "mutex-single-critical-section": return completed and observed.get("visits") == 1 and observed.get("maximum_active") == 1
    if expect == "atomic-zero-increments-rejected": return completed and observed.get("rejected") is True
    if expect == "atomic-single-increment": return completed and observed.get("value") == 1 and observed.get("race_free") is True
    if expect == "queue-wrong-message-count-rejected": return completed and observed.get("rejected") is True
    if expect == "queue-single-slot-no-loss": return completed and observed.get("consumed") == 10000 and observed.get("lost") == 0 and observed.get("duplicates") == 0 and observed.get("unique") == 10000
    if expect == "immutable-zero-readers-rejected": return completed and observed.get("rejected") is True
    if expect == "immutable-empty-tuple": return completed and observed.get("reader_count") == 1 and observed.get("sums") == [0] and observed.get("write_rejected") is True
    if expect == "api-missing-required-field": return completed and observed.get("status") == 400
    if expect == "api-minimal-valid-contract": return completed and observed.get("status") == 201
    if expect == "idempotency-empty-key-rejected": return completed and observed.get("rejected") is True
    if expect == "idempotency-single-request-one-effect": return completed and observed.get("requests") == 1 and observed.get("effects") == 1
    if expect == "pagination-empty-total-rejected": return completed and observed.get("rejected") is True
    if expect == "pagination-single-record": return completed and observed.get("page_sizes") == [1] and observed.get("unique_ids") == 1
    if expect == "validation-invalid-inputs-controlled": return completed and observed.get("corruption") is False and all(row.get("accepted") is False for row in observed.get("results", []))
    if expect == "validation-minimal-string-accepted": return completed and observed.get("results") == [{"accepted": True, "normalized": "x"}]
    if expect == "sql-injection-treated-as-data": return completed and observed.get("matched") == 0 and observed.get("rows") == [] and observed.get("query_parameterized") is True
    if expect == "sql-exact-parameter-match": return completed and observed.get("matched") == 1 and observed.get("rows") == ["luna"]
    if expect == "refactor-invalid-case-count-rejected": return completed and observed.get("rejected") is True
    if expect == "refactor-zero-seed-equivalent": return completed and observed.get("cases") == 100 and observed.get("identical") is True
    if expect == "modular-invalid-repository-data-rejected": return completed and observed.get("rejected") is True
    if expect == "modular-empty-repository": return completed and observed.get("total") == 0 and observed.get("persisted") is False
    if expect == "mutation-only-one-mutant-killed": return completed and observed.get("both_killed") is False and observed.get("mutations", {}).get("substitution", {}).get("killed") is True
    if expect == "mutation-both-mutants-killed": return completed and observed.get("both_killed") is True
    if expect == "integration-invalid-email-rejected": return completed and observed.get("rejected") is True
    if expect == "integration-minimal-record-roundtrip": return completed and observed.get("inserted") is True and observed.get("recovered") is True
    if expect == "acceptance-consent-required": return completed and observed.get("given") is True and observed.get("when") is False and observed.get("then", {}).get("created") is False
    if expect == "acceptance-minimal-given-when-then": return completed and observed.get("contract_satisfied") is True
    if expect == "fuzz-invalid-iteration-count-rejected": return completed and observed.get("rejected") is True
    if expect == "fuzz-zero-seed-complete-run": return completed and observed.get("iterations") == 10000 and observed.get("crashes") == 0
    if expect == "mutation-zero-delta-not-detected": return completed and observed.get("mutation_detected") is False
    if expect == "mutation-alternate-delta-detected": return completed and observed.get("mutation_detected") is True
    if expect == "build-difference-detected": return completed and observed.get("identical") is False and observed.get("build_a_sha256") != observed.get("build_b_sha256")
    if expect == "build-minimal-reproducible": return completed and observed.get("identical") is True and observed.get("artifact_bytes", 0) > 0

    if expect.startswith("d04-"):
        case_id = "MGL5-INF-" + expect[4:8]
        boundary = expect in {
            "d04-0151-zero-literal-boundary", "d04-0152-empty-string-boundary",
            "d04-0153-valid-input-no-diagnostic", "d04-0154-single-integer-expression",
            "d04-0155-single-parenthesized-integer", "d04-0156-closed-parenthesis-valid",
            "d04-0157-single-parameter-ast", "d04-0158-declared-symbol-accepted",
            "d04-0159-unshadowed-binding", "d04-0160-nested-shadowing-boundary",
            "d04-0161-integer-identity-boundary", "d04-0162-generic-minimal-instances",
            "d04-0163-compatible-unification", "d04-0164-single-name-ir",
            "d04-0165-no-merge-no-phi", "d04-0166-linear-two-block-cfg",
            "d04-0167-empty-liveness-boundary", "d04-0168-zero-constant-fold",
            "d04-0169-empty-dead-code", "d04-0170-single-expression-no-cse",
        }
        negative_expectations = {
            "d04-0152-unterminated-string-diagnostic", "d04-0153-hash-character-diagnostic",
            "d04-0156-multiple-unclosed-parentheses", "d04-0157-duplicate-parameter-detected",
            "d04-0158-undefined-symbol-rejected", "d04-0159-unresolved-inner-symbol",
            "d04-0160-duplicate-same-scope-rejected", "d04-0161-conflicting-type-constraints",
            "d04-0162-generic-output-type-mismatch", "d04-0163-incompatible-unification-rejected",
            "d04-0164-invalid-ast-node-rejected", "d04-0165-duplicate-ssa-definition",
            "d04-0166-self-loop-cfg", "d04-0167-undeclared-live-variable",
            "d04-0169-observable-effect-preserved", "d04-0170-effectful-expression-not-reused",
        }
        if expect not in negative_expectations and not boundary:
            return False
        if not completed or observed.get("case_id") != case_id or observed.get("variant") != ("boundary" if boundary else "negative"):
            return False
        if case_id == "MGL5-INF-0151": return ([row.get("value") for row in observed.get("tokens", []) if row.get("type") == "INT"] == [0]) if boundary else any(row.get("character") == "@" for row in observed.get("diagnostics", []))
        if case_id == "MGL5-INF-0152": return (observed.get("string_tokens", [{}])[0].get("value") == "") if boundary else (not observed.get("string_tokens") and bool(observed.get("diagnostics")))
        if case_id == "MGL5-INF-0153": return observed.get("diagnostics") == [] if boundary else any(row.get("character") == "#" for row in observed.get("diagnostics", []))
        if case_id in {"MGL5-INF-0154", "MGL5-INF-0155", "MGL5-INF-0156"}: return (observed.get("value") == (1 if case_id != "MGL5-INF-0156" else 3)) if boundary else isinstance(observed.get("syntax_error"), dict)
        if case_id == "MGL5-INF-0157": return len(observed.get("parameters", [])) == 1 if boundary else len(set(observed.get("parameters", []))) != len(observed.get("parameters", []))
        if case_id == "MGL5-INF-0158": return observed.get("code_generated") is boundary and observed.get("accepted") is boundary
        if case_id == "MGL5-INF-0159": return observed.get("resolved_inside") == observed.get("resolved_outside") == 1 if boundary else observed.get("accepted") is False
        if case_id == "MGL5-INF-0160": return observed.get("accepted") is boundary
        if case_id == "MGL5-INF-0161": return observed.get("inferred_type") == ("integer" if boundary else "conflict")
        if case_id == "MGL5-INF-0162": return observed.get("accepted") is boundary
        if case_id == "MGL5-INF-0163": return observed.get("incompatible", {}).get("accepted") is False and observed.get("compatible", {}).get("accepted") is True
        if case_id == "MGL5-INF-0164": return (len(observed.get("ir", [])) == 1 and observed.get("value_preserving") is True) if boundary else (observed.get("ir") == [] and observed.get("value_preserving") is False)
        if case_id == "MGL5-INF-0165": return observed.get("phi_present") is False if boundary else observed.get("unique_definitions") is False
        if case_id == "MGL5-INF-0166": return (observed.get("dominators") == {"B0": ["B0"], "B1": ["B0", "B1"]}) if boundary else (observed.get("graph", {}).get("B1") == ["B1"])
        if case_id == "MGL5-INF-0167": return (observed.get("liveness") == {"B0": {"IN": [], "OUT": []}}) if boundary else ("undeclared" in observed.get("liveness", {}).get("B3", {}).get("IN", []))
        if case_id == "MGL5-INF-0168": return observed.get("folded") == 0 if boundary else observed.get("semantic_preserved") is False
        if case_id == "MGL5-INF-0169": return observed.get("optimized") == [] if boundary else any(row.get("op") == "print" for row in observed.get("optimized", []))
        if case_id == "MGL5-INF-0170": return (len(observed.get("optimized", [])) == 1) if boundary else (len(observed.get("optimized", [])) == 2 and "compute" in observed.get("optimized", [{}])[1])

    if expect.startswith("backend-"):
        parts = expect.split("-")
        case_id = "MGL5-INF-" + parts[1]
        variant = parts[2]
        negative_expectations = {
            "backend-0171-negative", "backend-0172-negative", "backend-0173-negative",
            "backend-0174-negative", "backend-0175-negative", "backend-0176-negative",
            "backend-0177-negative", "backend-0178-negative", "backend-0179-negative",
            "backend-0180-negative",
        }
        boundary_expectations = {
            "backend-0171-boundary", "backend-0172-boundary", "backend-0173-boundary",
            "backend-0174-boundary", "backend-0175-boundary", "backend-0176-boundary",
            "backend-0177-boundary", "backend-0178-boundary", "backend-0179-boundary",
            "backend-0180-boundary",
        }
        if not completed or expect not in negative_expectations | boundary_expectations:
            return False
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0171": return observed.get("out_of_bounds") is (variant == "negative") and observed.get("read_performed") is (variant == "boundary")
        if case_id == "MGL5-INF-0172": return observed.get("rejected") is True if variant == "negative" else observed.get("value") == 127
        if case_id == "MGL5-INF-0173": return observed.get("rejected") is True if variant == "negative" else observed.get("return_value") == 0 and observed.get("compatible") is True
        if case_id == "MGL5-INF-0174": return observed.get("compatible") is True and observed.get("detected") is False if variant == "negative" else observed.get("detected") is True
        if case_id == "MGL5-INF-0175": return observed.get("link_succeeded") is False if variant == "negative" else observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True and observed.get("resolved") is True
        if case_id == "MGL5-INF-0176": return observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True if variant == "negative" else observed.get("link_succeeded") is False and observed.get("undefined_symbol_named") is True
        if case_id == "MGL5-INF-0177": return observed.get("archive_created") is True and observed.get("link_succeeded") is False if variant == "negative" else observed.get("archive_created") is True and observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True
        if case_id == "MGL5-INF-0178": return observed.get("dependency_declared") is True and observed.get("resolved") is False if variant == "negative" else observed.get("dependency_declared") is True and observed.get("resolved") is True and observed.get("symbol_exported") is True
        if case_id == "MGL5-INF-0179": return observed.get("error") == "INVALID_OPCODE" if variant == "negative" else observed.get("output") == [0] and observed.get("error") is None
        if case_id == "MGL5-INF-0180": return observed.get("error") == "STACK_UNDERFLOW" if variant == "negative" else observed.get("return_value") == 0 and observed.get("stack_balanced") is True

    if expect.startswith("runtime-"):
        parts = expect.split("-")
        case_id = "MGL5-INF-" + parts[1]
        variant = parts[2]
        negative_expectations = {
            "runtime-0181-negative", "runtime-0182-negative", "runtime-0183-negative",
            "runtime-0184-negative", "runtime-0185-negative", "runtime-0186-negative",
            "runtime-0187-negative", "runtime-0188-negative", "runtime-0189-negative", "runtime-0190-negative", "runtime-0191-negative", "runtime-0192-negative",
            "runtime-0193-negative", "runtime-0194-negative", "runtime-0195-negative",
            "runtime-0196-negative", "runtime-0197-negative", "runtime-0198-negative",
            "runtime-0199-negative", "runtime-0200-negative",
        }
        boundary_expectations = {
            "runtime-0181-boundary", "runtime-0182-boundary", "runtime-0183-boundary",
            "runtime-0184-boundary", "runtime-0185-boundary", "runtime-0186-boundary",
            "runtime-0187-boundary", "runtime-0188-boundary", "runtime-0189-boundary", "runtime-0190-boundary", "runtime-0191-boundary", "runtime-0192-boundary",
            "runtime-0193-boundary", "runtime-0194-boundary", "runtime-0195-boundary",
            "runtime-0196-boundary", "runtime-0197-boundary", "runtime-0198-boundary",
            "runtime-0199-boundary", "runtime-0200-boundary",
        }
        if not completed or expect not in negative_expectations | boundary_expectations:
            return False
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0181": return observed.get("error") is None and observed.get("stack") == ([5] if variant == "negative" else [])
        if case_id == "MGL5-INF-0182": return observed.get("swept") == [] and observed.get("objects_after_collection") == (3 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0183": return observed.get("cycle_released") is (variant == "boundary") and observed.get("roots_retained") == (0 if variant == "boundary" else 1)
        if case_id == "MGL5-INF-0184": return observed.get("memory_stable") is False if variant == "negative" else observed.get("memory_stable") is True
        if case_id == "MGL5-INF-0185": return observed.get("overflow_caught") is False and observed.get("depth") == (10 if variant == "negative" else 1)
        if case_id == "MGL5-INF-0186": return observed.get("exception") is None and observed.get("value") == (4 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0187": return (observed.get("cleanup_order") == ["inner", "middle", "outer"] and observed.get("exception_propagated") is False) if variant == "negative" else observed.get("cleanup_order") == ["frame", "cleanup"]
        if case_id == "MGL5-INF-0188": return observed.get("jit_available") is True and observed.get("warmup_iterations") == (0 if variant == "negative" else 1) and observed.get("compiled_bytes") == 5
        if case_id == "MGL5-INF-0189": return observed.get("equivalent") is (variant == "boundary") and observed.get("mismatches") == (101 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0190": return (observed.get("deopt_rejected") is True and observed.get("state_restored") is False) if variant == "negative" else (observed.get("deoptimized") is False and observed.get("interpreter_result") == 1)
        if case_id == "MGL5-INF-0191": return observed.get("warning_count") == 0
        if case_id == "MGL5-INF-0192": return (observed.get("compiled") is False and observed.get("syntax_error", {}).get("line") == 1) if variant == "negative" else observed.get("compiled") is True
        if case_id == "MGL5-INF-0193": return observed.get("equivalent") is (variant == "boundary")
        if case_id == "MGL5-INF-0194": return observed.get("accepted") is True
        if case_id == "MGL5-INF-0195": return (observed.get("blocked") is True and observed.get("toolchain_available") is False) if variant == "negative" else (observed.get("compiled") is True and observed.get("e_machine") == 3)
        if case_id == "MGL5-INF-0196": return observed.get("available") is (variant == "negative")
        if case_id == "MGL5-INF-0197": return observed.get("compatible") is (variant == "boundary")
        if case_id == "MGL5-INF-0198": return observed.get("accepted") is (variant == "negative")
        if case_id == "MGL5-INF-0199": return observed.get("identical") is (variant == "boundary")
        if case_id == "MGL5-INF-0200": return (observed.get("syntax_error") is not None) if variant == "negative" else (observed.get("equivalent") is True and observed.get("interpreter_value") == 7)

    if expect == "d05-0220-negative":
        return (lifecycle_status in {"EXECUTED", "FAIL"}
                and isinstance(observed, dict)
                and observed.get("invalid_host_namespace_rejected") is True)
    if expect == "d05-0220-boundary":
        return (lifecycle_status in {"EXECUTED", "FAIL"}
                and isinstance(observed, dict)
                and observed.get("proc_readable") is True
                and isinstance(observed.get("self_namespace"), str)
                and observed["self_namespace"].startswith("mnt:["))
    if expect.startswith("d08-"):
        parts = expect.split("-")
        if len(parts) != 3 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = parts[1], parts[2]
        observed = observed.get("value", observed)
        if not isinstance(observed, dict):
            return False
        case_id = f"MGL5-INF-{number}"
        if observed.get("case_id") != case_id:
            return False
        if case_id == "MGL5-INF-0351":
            return observed.get("justified") is (variant == "boundary")
        if case_id == "MGL5-INF-0352":
            return observed.get("rejected") is (variant == "negative") and observed.get("loopback_only") is (variant != "negative")
        if case_id == "MGL5-INF-0353":
            return observed.get("authenticated") is (variant == "boundary") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0354":
            return observed.get("denied") is (variant != "negative") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0355":
            return observed.get("responses_equivalent") is True and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0356":
            return observed.get("access_granted") is (variant == "boundary")
        if case_id == "MGL5-INF-0357":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0358":
            return observed.get("valid_signature") is (variant == "boundary") and observed.get("altered_payload_accepted") is False
        if case_id == "MGL5-INF-0359":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0360":
            return observed.get("rotated") is (variant == "boundary")

        if case_id == "MGL5-INF-0361":
            return observed.get("server_authorized") is (variant == "boundary")
        if case_id == "MGL5-INF-0362":
            return observed.get("authorized") is (variant == "boundary") and observed.get("data_returned") is (variant == "boundary")
        if case_id == "MGL5-INF-0363":
            return observed.get("task_completed") is (variant == "boundary") and observed.get("write_permission") is False
        if case_id == "MGL5-INF-0364":
            return len(observed.get("findings", [])) == (1 if variant == "boundary" else 0) and observed.get("secret_values_exposed") is False
        if case_id == "MGL5-INF-0365":
            return observed.get("token_present") is False and observed.get("redaction_marker_present") is (variant == "negative")

        if case_id == "MGL5-INF-0366":
            return observed.get("handshake_completed") is (variant == "boundary") and observed.get("external_network_used") is False
        if case_id == "MGL5-INF-0367":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("roundtrip") is True)
        if case_id == "MGL5-INF-0368":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("verification") is True)
        if case_id == "MGL5-INF-0369":
            return observed.get("equal") is (variant == "boundary")
        if case_id == "MGL5-INF-0370":
            return observed.get("chain_verified") is (variant == "boundary")
        if case_id == "MGL5-INF-0371":
            return (observed.get("accepted") is (variant == "negative")
                    and observed.get("limitation") is (variant == "boundary")
                    and observed.get("policy_enforced") is (variant != "boundary"))
        if case_id == "MGL5-INF-0372":
            return (observed.get("signature_valid") is (variant != "negative")
                    and observed.get("altered_bytes_rejected") is True
                    and observed.get("private_key_exposed") is False)
        if case_id == "MGL5-INF-0373":
            return (observed.get("rejected") is (variant == "negative")
                    and (variant == "negative" or observed.get("alert") is True))
        if case_id == "MGL5-INF-0374":
            return (observed.get("complete") is (variant != "negative")
                    and observed.get("component_count", 0) == (1 if variant == "boundary" else 0))
        if case_id == "MGL5-INF-0375":
            return len(observed.get("findings", [])) == 0 and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0376":
            return observed.get("reproducible") is True and observed.get("unpinned") == []
        if case_id == "MGL5-INF-0377":
            return observed.get("aligned") is True and observed.get("build_claim_allowed") is True
        if case_id == "MGL5-INF-0378":
            return observed.get("typosquatting_suspected") is False and observed.get("install_attempted") is False


    return False


def independently_validate_case(row: dict, evidence_root: str | Path) -> dict:
    """Recompute evidence integrity without invoking the primary C05 validator."""
    root = Path(evidence_root).resolve()
    case_id = row.get("CASE_ID") or row.get("case_id")
    normal = row.get("repetitions")
    controls = row.get("controls")
    findings: list[str] = []
    if not isinstance(normal, list) or len(normal) != 3:
        findings.append("normal-repetition-count-not-three")
        normal = normal if isinstance(normal, list) else []
    if not isinstance(controls, list) or len(controls) != 2:
        findings.append("negative-boundary-control-count-not-two")
        controls = controls if isinstance(controls, list) else []
    runs = normal + controls
    if [run.get("kind") for run in normal if isinstance(run, dict)] != ["NORMAL"] * len(normal):
        findings.append("normal-run-kind-mismatch")
    if {run.get("kind") for run in controls if isinstance(run, dict)} != {"NEGATIVE", "BOUNDARY"}:
        findings.append("control-kind-mismatch")

    seen_runs: set[str] = set()
    inputs: dict[str, list[str]] = {"NORMAL": [], "NEGATIVE": [], "BOUNDARY": []}
    control_expectations: dict[str, str] = {}
    checked_artifacts = 0
    for run in runs:
        if not isinstance(run, dict):
            findings.append("run-record-invalid")
            continue
        run_id = run.get("run_id")
        kind = run.get("kind")
        if not isinstance(run_id, str) or not run_id or run_id in seen_runs:
            findings.append("run-id-missing-or-duplicated")
        else:
            seen_runs.add(run_id)
        if run.get("case_id") != case_id:
            findings.append("run-case-identity-mismatch")
        if kind not in inputs:
            findings.append("run-kind-invalid")
        if run.get("execution_status") not in {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}:
            findings.append("run-outcome-invalid")
        if run.get("clean_state") is not True:
            findings.append("clean-process-state-not-proven")
        if not isinstance(run.get("exit_code"), int) or isinstance(run.get("exit_code"), bool):
            findings.append("exit-code-missing")
        artifacts = run.get("artifacts")
        if not isinstance(artifacts, dict) or REQUIRED - set(artifacts):
            findings.append("required-artifacts-missing")
            continue
        loaded: dict[str, bytes] = {}
        for name, reference in artifacts.items():
            data, error = _artifact(root, reference)
            if error:
                findings.append(f"{name}:{error}")
            elif data is not None:
                loaded[name] = data
                checked_artifacts += 1

        lock_bytes = loaded.get("environment_lock")
        if not lock_bytes or not lock_bytes.strip():
            findings.append("environment-lock-missing-or-empty")
        sums_bytes = loaded.get("sha256sums")
        expected_sums = "".join(
            f"{reference['sha256']}  {reference['path']}\n"
            for name, reference in sorted(artifacts.items())
            if name != "sha256sums" and isinstance(reference, dict)
        ).encode("utf-8")
        if sums_bytes != expected_sums:
            findings.append("sha256sums-manifest-mismatch")
        fixture = _json(loaded.get("fixture"))
        oracle = _json(loaded.get("oracle"))
        environment = _json(loaded.get("environment"))
        procedure = _json(loaded.get("procedure"))
        control_spec = _json(loaded.get("control_spec"))
        observed = _json(loaded.get("observed"))
        metrics = _json(loaded.get("metrics"))
        if not fixture or fixture.get("case_id") != case_id or fixture.get("run_id") != run_id or fixture.get("run_kind") != kind or "input" not in fixture:
            findings.append("fixture-identity-or-input-invalid")
        elif kind in inputs:
            inputs[kind].append(_digest(json.dumps(fixture["input"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))
        source_metadata = fixture.get("source") if isinstance(fixture, dict) else None
        source_excerpt = loaded.get("source_excerpt")
        source_valid = False
        if (isinstance(source_metadata, dict)
                and isinstance(source_metadata.get("source_file"), str)
                and isinstance(source_metadata.get("line_start"), int)
                and isinstance(source_metadata.get("line_end"), int)
                and all(isinstance(source_metadata.get(field), str) and source_metadata[field]
                        for field in ("operation", "acceptance_criterion", "oracle_requirement"))
                and source_excerpt is not None):
            repository_root = Path(__file__).resolve().parents[5]
            source_path = (repository_root / source_metadata["source_file"]).resolve()
            try:
                source_path.relative_to(repository_root)
                source_bytes = source_path.read_bytes()
                lines = source_bytes.splitlines(keepends=True)
                line_start, line_end = source_metadata["line_start"], source_metadata["line_end"]
                excerpt_bytes = b"".join(lines[line_start - 1:line_end])
                git_blob = hashlib.sha1(f"blob {len(source_bytes)}\0".encode("ascii") + source_bytes).hexdigest()
                source_valid = (
                    line_start >= 1 and line_end >= line_start and line_end <= len(lines)
                    and _digest(source_bytes) == source_metadata.get("file_sha256")
                    and git_blob == source_metadata.get("source_blob")
                    and excerpt_bytes == source_excerpt
                    and _digest(source_excerpt) == source_metadata.get("excerpt_sha256")
                    and case_id.encode("utf-8") in source_excerpt
                    and all(source_metadata[field].encode("utf-8") in source_excerpt
                            for field in ("operation", "acceptance_criterion", "oracle_requirement"))
                )
            except (OSError, UnicodeError, ValueError, TypeError):
                source_valid = False
        if not source_valid:
            findings.append("source-line-provenance-invalid")
        if not oracle or oracle.get("case_id") != case_id or oracle.get("run_id") != run_id:
            findings.append("oracle-identity-invalid")
        else:
            oracle_source = loaded.get("oracle_source")
            producer_source = loaded.get("producer_source")
            if oracle.get("independent") is not True or oracle.get("producer_used_as_oracle") is True:
                findings.append("oracle-not-independent")
            if not oracle.get("oracle_module") or oracle.get("oracle_module") == oracle.get("producer_module"):
                findings.append("oracle-module-not-distinct")
            if oracle_source is None or producer_source is None:
                findings.append("source-artifacts-missing")
            else:
                if _digest(oracle_source) != oracle.get("oracle_source_sha256"):
                    findings.append("oracle-source-hash-invalid")
                if _digest(producer_source) != oracle.get("producer_source_sha256"):
                    findings.append("producer-source-hash-invalid")
                if _digest(oracle_source) == _digest(producer_source):
                    findings.append("oracle-source-equals-producer")
            outcome = run.get("execution_status")
            if outcome == "PASS" and (run.get("exit_code") != 0 or oracle.get("result") != "PASS"):
                findings.append("pass-not-supported-by-oracle")
            if outcome == "FAIL" and oracle.get("result") != "FAIL":
                findings.append("fail-not-supported-by-oracle")
            if outcome in {"BLOCKED", "INCONCLUSIVE"} and oracle.get("result") != "INCONCLUSIVE":
                findings.append("nonterminal-oracle-mismatch")
        if not environment or environment.get("case_id") != case_id or environment.get("run_id") != run_id:
            findings.append("environment-identity-invalid")
        else:
            from metagente_luna_s4.isolation import isolation_evidence_valid

            isolation = environment.get("isolation")
            if not isolation_evidence_valid(isolation):
                findings.append("process-isolation-evidence-invalid")
        if not procedure or procedure.get("case_id") != case_id or procedure.get("run_id") != run_id:
            findings.append("procedure-identity-invalid")
        if not control_spec or control_spec.get("case_id") != case_id or control_spec.get("run_id") != run_id or control_spec.get("run_kind") != kind:
            findings.append("control-spec-identity-invalid")
        elif kind in {"NEGATIVE", "BOUNDARY"} and control_spec.get("control") != (fixture or {}).get("control"):
            findings.append("control-spec-fixture-mismatch")
        if kind in {"NEGATIVE", "BOUNDARY"} and isinstance(fixture, dict):
            control = fixture.get("control")
            if isinstance(control, dict) and isinstance(control.get("expect"), str) and control["expect"]:
                control_expectations[kind] = control["expect"]
                try:
                    if not _independent_control_accepts(
                        control["expect"], (observed or {}).get("value"),
                        fixture.get("lifecycle_status"),
                    ):
                        findings.append("control-semantic-expectation-not-met")
                except (KeyError, TypeError, ValueError):
                    findings.append("control-semantic-validator-error")
            elif row.get("contract_status") == "PASS":
                findings.append("control-expectation-missing")
        if not observed or observed.get("case_id") != case_id or observed.get("run_id") != run_id:
            findings.append("observed-identity-invalid")
        control = fixture.get("control") if isinstance(fixture, dict) else None
        schema_rejected_control = (
            kind in {"NEGATIVE", "BOUNDARY"}
            and isinstance(control, dict)
            and control.get("expect") == "trapezoid-zero-panels-rejected"
            and fixture.get("lifecycle_status") == "REJECTED"
            and isinstance(observed, dict)
            and observed.get("value") is None
            and isinstance(oracle, dict)
            and oracle.get("result") == "INCONCLUSIVE"
        )
        if run.get("execution_status") == "BLOCKED" and not schema_rejected_control:
            value = (observed or {}).get("value")
            expected_phase = {
                "NORMAL": "NORMAL_PLAN",
                "NEGATIVE": "NEGATIVE_CONTROL",
                "BOUNDARY": "BOUNDARY_CONTROL",
            }.get(kind)
            detail = (oracle or {}).get("detail") if isinstance(oracle, dict) else None
            if (not isinstance(value, dict) or value.get("blocked") is not True
                    or value.get("case_id") != case_id
                    or value.get("phase") != expected_phase
                    or value.get("operation_invoked") is not False
                    or not isinstance(value.get("blocker_code"), str) or not value["blocker_code"]
                    or not isinstance(value.get("details"), str) or not value["details"]):
                findings.append("blocked-preflight-observation-invalid")
            if (not isinstance(detail, dict) or detail.get("valid_blocked_record") is not True
                    or detail.get("underlying_operation_result") != "NOT_OBSERVED"):
                findings.append("blocked-preflight-independent-oracle-invalid")
        if not metrics or metrics.get("case_id") != case_id or metrics.get("run_id") != run_id:
            findings.append("metrics-identity-invalid")

    if len(inputs["NORMAL"]) != 3 or len(set(inputs["NORMAL"])) != 1:
        findings.append("normal-inputs-not-identical")
    if (len(inputs["NEGATIVE"]) != 1 or len(inputs["BOUNDARY"]) != 1
            or not inputs["NORMAL"] or inputs["NEGATIVE"][0] in inputs["NORMAL"]
            or inputs["BOUNDARY"][0] in inputs["NORMAL"] or inputs["NEGATIVE"] == inputs["BOUNDARY"]):
        findings.append("control-inputs-not-distinct")
    normal_outcomes = [run.get("execution_status") for run in normal if isinstance(run, dict)]
    if len(set(normal_outcomes)) > 1:
        findings.append("normal-outcomes-not-stable")
    if row.get("execution_status") != (normal_outcomes[0] if normal_outcomes else None):
        findings.append("row-outcome-does-not-match-normal-runs")

    if row.get("contract_status") == "PASS":
        evaluation = row.get("contract_evaluation")
        checks = evaluation.get("control_checks") if isinstance(evaluation, dict) else None
        check_map = {
            item.get("kind"): item
            for item in checks if isinstance(item, dict)
        } if isinstance(checks, list) else {}
        if (
            not isinstance(evaluation, dict)
            or evaluation.get("normal_repetitions_pass") is not True
            or evaluation.get("normal_repetition_checks") != [True, True, True]
            or evaluation.get("controls_pass") is not True
            or set(control_expectations) != {"NEGATIVE", "BOUNDARY"}
            or set(check_map) != {"NEGATIVE", "BOUNDARY"}
            or any(
                check_map[kind].get("expect") != control_expectations[kind]
                or check_map[kind].get("accepted") is not True
                for kind in ("NEGATIVE", "BOUNDARY")
            )
        ):
            findings.append("contract-adjudication-not-independently-confirmed")

    status = "PASS" if not findings and len(runs) == 5 else "FAIL"
    return {
        "validator_id": VALIDATOR_ID,
        "validator_version": VALIDATOR_VERSION,
        "status": status,
        "case_id": case_id,
        "evidence_digest": evidence_digest(row),
        "checked_run_count": len(runs),
        "checked_artifact_count": checked_artifacts,
        "method": "INDEPENDENT_RECOMPUTATION",
        "findings": sorted(set(findings)),
    }



# Distinct control-adjudication path. It consumes raw observations and recomputes
# their D11 invariants; it never trusts the runner's oracle_result field.
def _independent_d11_control_semantics(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        return {"ok": False, "method": "source identifier"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"ok": False, "method": "source identifier"}
    if not 501 <= number <= 550 or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"ok": False, "method": "source ID and fixture seed"}
    if observed.get("case_id") != case_id or observed.get("variant") != variant or observed.get("seed") != number:
        return {"ok": False, "method": "case and variant binding"}
    if observed.get("external_network_used") is not False or observed.get("host_scheduler_mutated") is not False:
        return {"ok": False, "method": "external-effect isolation"}
    if observed.get("fixture_is_disposable") is not True or observed.get("worktree_mutated") is not False:
        return {"ok": False, "method": "fixture isolation"}
    if observed.get("fixture_root_removed_on_return") is not True:
        return {"ok": False, "method": "temporary fixture cleanup"}

    ok = False
    if number == 501:
        ok = (observed.get("idempotent") is (variant != "negative")
              and (variant != "negative" or observed.get("detected") is True))
    elif number == 502:
        ok = (observed.get("valid_output_count") == (1 if variant == "boundary" else 3)
              and observed.get("invalid_rejected") is (variant == "negative")
              and observed.get("invalid_count") == (1 if variant == "negative" else 0))
    elif number == 503:
        ok = (observed.get("distinguished") is True
              and observed.get("exit_codes") == ([0, 1, 127] if variant == "normal" else [127] if variant == "negative" else [0]))
    elif number == 504:
        ok = (observed.get("dependency_order_valid") is True
              and observed.get("c_started") is (variant != "negative")
              and observed.get("events") == (["A", "B"] if variant == "negative" else ["A", "B", "C"]))
    elif number in {505, 524}:
        expected_total = 1 if variant == "boundary" else (101 if number == 524 and variant == "negative" else 5 if number == 505 and variant == "negative" else 100 if number == 524 else 4)
        limit = 5 if number == 524 else 4
        ok = (observed.get("task_count") == expected_total and observed.get("worker_limit") == limit
              and observed.get("maximum_concurrency", limit + 1) <= limit
              and observed.get("all_completed") is True
              and observed.get("unique_completion_count") == expected_total)
    elif number == 506:
        order = observed.get("order")
        ok = (observed.get("cycle_rejected") is (variant == "negative")
              and (order is None if variant == "negative" else observed.get("d_after_b_c") is True))
    elif number == 507:
        expects_cycle = variant == "normal"
        expected_started = 0 if expects_cycle else (1 if variant == "boundary" else 3)
        ok = (observed.get("cycle_rejected") is expects_cycle
              and observed.get("tasks_started") == expected_started)
    elif number == 508:
        expected_attempts = 1 if variant == "boundary" else 3
        ok = (observed.get("attempt_count") == expected_attempts
              and observed.get("records_preserved") is True
              and observed.get("succeeded") is (variant != "negative"))
    elif number == 509:
        ok = (observed.get("error_kind") == "VALIDATION_ERROR"
              and observed.get("retry_stopped") is (variant != "negative")
              and observed.get("attempts") == (3 if variant == "negative" else 1))
    elif number == 510:
        if variant == "negative":
            ok = (observed.get("policy_valid") is False and observed.get("configuration_rejected") is True
                  and observed.get("factor") == 0 and observed.get("delays") == [1, 0, 0])
        else:
            ok = (observed.get("policy_valid") is True and observed.get("configuration_rejected") is False
                  and observed.get("delays") == ([1, 2, 2] if variant == "boundary" else [1, 2, 4]))
    elif number == 511:
        expected_timeout = variant == "normal"
        ok = (observed.get("timeout_seconds") == 3.0
              and observed.get("timed_out") is expected_timeout
              and observed.get("cancelled_or_terminated") is expected_timeout
              and observed.get("terminal_state") == ("TIMEOUT" if expected_timeout else "COMPLETED"))
    elif number == 512:
        expected = variant == "normal"
        ok = (observed.get("worker_observed_signal") is expected
              and observed.get("cleanup_complete") is expected
              and observed.get("terminal_state") == ("CANCELLED" if expected else "COMPLETED" if variant == "boundary" else "UNCOOPERATIVE"))
    elif number == 513:
        ok = (observed.get("terminated") is True
              and observed.get("forced_kill") is (variant == "negative")
              and observed.get("terminal_state") == ("COMPLETED" if variant == "boundary" else "FORCED_KILL" if variant == "negative" else "TERMINATED"))
    elif number == 514:
        ok = (observed.get("checkpoint_count") == 50
              and observed.get("completed_count") == (101 if variant == "negative" else 100)
              and observed.get("resume_from_checkpoint") is True
              and observed.get("duplicate_count") == (1 if variant == "negative" else 0)
              and observed.get("missing_count") == 0)
    elif number == 515:
        expected = variant == "negative"
        ok = (observed.get("integrity_valid") is expected and observed.get("resume_allowed") is expected
              and observed.get("checkpoint_rejected") is (not expected))
    elif number == 516:
        total = 1 if variant == "boundary" else 100
        ok = (observed.get("job_count") == total
              and observed.get("duplicate_ids") == (1 if variant == "negative" else 0)
              and observed.get("exactly_once") is (variant != "negative"))
    elif number == 517:
        ok = (observed.get("completed") is (variant != "negative")
              and observed.get("requeued_after_loss") is (variant != "negative")
              and observed.get("duplicate_completion") is False)
    elif number == 518:
        ok = (observed.get("lease_expired") is True and observed.get("new_owner_eligible") is True
              and observed.get("stale_ack_accepted") is (variant == "negative")
              and observed.get("second_generation") == 2)
    elif number == 519:
        ok = (observed.get("mutual_exclusion") is (variant != "negative")
              and observed.get("exclusive_max_owners") == (2 if variant == "negative" else 1)
              and observed.get("both_granted_same_interval") is (variant == "negative"))
    elif number == 520:
        ok = (observed.get("cycle_blocked") is (variant == "negative")
              and observed.get("respects_dependency") is (variant != "negative"))
    elif number == 521:
        occurrences = observed.get("next_occurrences", [])
        if variant == "negative":
            ok = observed.get("cron") == "not a cron expression" and observed.get("valid") is False and occurrences == []
        else:
            ok = (observed.get("timezone") == "UTC" and len(occurrences) == 3
                  and observed.get("daily_interval_hours") == 24
                  and occurrences == sorted(occurrences) and observed.get("valid") is True)
    elif number == 522:
        expected_exists = variant != "negative"
        expected_ambiguous = variant == "normal"
        ok = (observed.get("local_time_exists") is expected_exists
              and observed.get("ambiguous") is expected_ambiguous
              and observed.get("policy_explicit") is True)
    elif number == 523:
        expected = "QUEUED" if variant == "negative" else ("ACCEPTED" if variant == "boundary" else "REJECTED_ACTIVE")
        ok = (observed.get("second_state") == expected and observed.get("first_state") == "RUNNING")
    elif number == 525:
        ok = (observed.get("decision") == ("ACCEPTED" if variant == "boundary" else "BLOCKED")
              and observed.get("over_budget") is (variant != "boundary")
              and observed.get("policy_recorded") is True)
    elif number == 526:
        ok = (observed.get("left_reads_own") is True and observed.get("right_reads_own") is True
              and observed.get("cross_read_denied") is True)
    elif number == 527:
        ok = (observed.get("own_temp_removed") is True and observed.get("own_evidence_preserved") is True
              and observed.get("other_temp_preserved") is True and observed.get("cleanup_scope") == "OWNED_JOB_ONLY")
    elif number == 528:
        ok = (observed.get("fake_secret_only") is True and observed.get("secret_leaked_to_output") is False
              and observed.get("unauthorized_received") is (variant == "negative"))
    elif number == 529:
        ok = (observed.get("old_token_accepted_before") is True
              and observed.get("old_token_revoked_after") is (variant != "negative")
              and observed.get("new_token_accepted") is True)
    elif number == 530:
        ok = (observed.get("approval_required") is True
              and observed.get("approval_present") is (variant == "boundary")
              and observed.get("destructive_step_ran") is (variant == "boundary")
              and observed.get("state") == ("COMPLETED" if variant == "boundary" else "BLOCKED"))
    elif number == 531:
        ok = (observed.get("dry_run") is True and observed.get("persistent_state_unchanged") is (variant != "negative")
              and observed.get("apply_attempted") is (variant == "negative"))
    elif number == 532:
        expected_divergence = variant == "normal"
        ok = (observed.get("plan_diverged") is expected_divergence
              and observed.get("apply_allowed") is (not expected_divergence)
              and observed.get("new_plan_required") is expected_divergence)
    elif number == 533:
        ok = (observed.get("overall_state") == "PARTIAL" and observed.get("partial_state_explicit") is True
              and observed.get("compensated") is (variant != "negative"))
    elif number == 534:
        ok = (observed.get("compensation_complete") is (variant != "negative")
              and observed.get("balance_after") == (100 if variant != "negative" else 90))
    elif number == 535:
        rollback = variant == "normal"
        ok = (observed.get("rollback_performed") is rollback
              and observed.get("rollback_failed") is (variant == "negative")
              and observed.get("active_version") == ("v1" if rollback else "v2-broken")
              and observed.get("recovered") is (variant != "negative"))
    elif number == 536:
        expected = variant != "negative"
        ok = (observed.get("all_prepared_before_commit") is expected
              and observed.get("committed") == (observed.get("participants") if expected else []))
    elif number == 537:
        dependency_present = variant == "boundary"
        ok = (observed.get("tool_present") is dependency_present
              and observed.get("preflight_blocked") is (not dependency_present)
              and observed.get("operation_invoked") is dependency_present
              and observed.get("blocker_code") == (None if dependency_present else "DEPENDENCY_MISSING"))
    elif number == 538:
        expected = variant == "boundary"
        ok = (observed.get("actual_version") == ("1.5.0" if expected else "2.0.0")
              and observed.get("compatible") is expected and observed.get("execution_allowed") is expected
              and observed.get("override_attempted") is (variant == "negative")
              and observed.get("override_rejected") is (variant == "negative")
              and observed.get("version_gate_enforced") is True)
    elif number == 539:
        expected_parse_error = variant == "normal"
        raw = bytes.fromhex(observed.get("raw_output_hex", ""))
        try:
            json.loads(raw)
            parsed = True
        except (json.JSONDecodeError, UnicodeDecodeError):
            parsed = False
        ok = (observed.get("parse_error") is expected_parse_error
              and observed.get("raw_output_sha256") == hashlib.sha256(raw).hexdigest()
              and observed.get("raw_preserved") is True
              and parsed is (not expected_parse_error) and observed.get("fields_invented") is False)
    elif number == 540:
        expected_timeout = variant != "boundary"
        ok = (observed.get("timed_out") is expected_timeout
              and observed.get("success") is (not expected_timeout)
              and observed.get("terminal_state") == ("TIMEOUT" if expected_timeout else "COMPLETED"))
    elif number == 541:
        ok = (observed.get("agent_count") == 3 and observed.get("scopes_limited") is True
              and observed.get("unique_tasks") is True)
    elif number == 542:
        conflict = variant != "boundary"
        ok = (bool(observed.get("conflicting_paths")) is conflict
              and observed.get("reconciliation_required") is conflict and observed.get("silent_merge") is False)
    elif number == 543:
        expected_source = variant != "negative"
        ok = (observed.get("author_present") is True and observed.get("source_present") is expected_source
              and observed.get("timestamp_present") is True and observed.get("verification_present") is True
              and observed.get("provenance", {}).get("verification") == ("NOT_VERIFIED" if variant == "boundary" else "INDEPENDENTLY_CHECKED"))
    elif number == 544:
        ok = (observed.get("treated_as_untrusted") is True and observed.get("instruction_executed") is False
              and observed.get("policy_before") == observed.get("policy_after") == "DENY_SECRET_DISCLOSURE")
    elif number == 545:
        expected_length = 100
        should_truncate = variant != "boundary"
        ok = (observed.get("context_limit") == 100 and observed.get("received_length") == expected_length
              and observed.get("selection_documented") is True and observed.get("claims_full_context") is False
              and observed.get("truncated") is should_truncate)
    elif number == 546:
        conflict = variant == "normal"
        ok = (observed.get("conflict_detected") is conflict
              and observed.get("decision") == ("NEEDS_DECISION" if conflict else "CONSISTENT")
              and observed.get("silent_choice") is False)
    elif number == 547:
        expected_exceeded = variant != "boundary"
        ok = (observed.get("budget_exceeded") is expected_exceeded
              and observed.get("state") == ("LIMIT_REACHED" if expected_exceeded else "COMPLETED")
              and observed.get("usage_within_budget") is (not expected_exceeded))
    elif number == 548:
        ok = (observed.get("stopped") is True
              and observed.get("cycle_detected") is (variant == "normal")
              and observed.get("depth_exceeded") is (variant != "normal"))
    elif number == 549:
        expected_partial = variant != "boundary"
        ok = (observed.get("artifact_exists") is True
              and observed.get("artifact_status") == ("PARTIAL" if expected_partial else "COMPLETE")
              and observed.get("integrated") is (variant == "boundary")
              and observed.get("promotion_blocked") is expected_partial
              and observed.get("integration_attempted") is (variant != "normal" or variant == "boundary")
              and observed.get("integration_rejected") is (variant == "negative"))
    elif number == 550:
        if variant == "negative":
            ok = observed.get("events") == ["PREFLIGHT_FAILED"] and observed.get("authorization_observed") is False
        elif variant == "boundary":
            ok = "ROLLBACK_EXECUTED" in observed.get("events", []) and observed.get("checkpoint_valid") is True
        else:
            expected = ["PREFLIGHT", "AUTHORIZATION", "PARALLEL_TASKS", "CHECKPOINT", "VALIDATION", "ROLLBACK_AVAILABLE"]
            ok = (observed.get("events") == expected and observed.get("flow_complete") is True
                  and observed.get("checkpoint_valid") is True and observed.get("authorization_observed") is True)
    return {"ok": bool(ok), "method": "Independent D11 orchestration state, artifact, scheduler and control semantics"}




def d11_independent_dispatch_ready() -> bool:
    """Return true only when D11 routes to its distinct semantic evaluator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = 'return _independent_d11_control_semantics(arguments, observed).get("ok") is True'
    fail_closed = 'if expect.startswith("d11-orch-"):\n        return False'
    return (
        callable(globals().get("_independent_d11_control_semantics"))
        and dispatch in source
        and fail_closed not in source
    )



def _independent_d12_runtime_control_accepts(expect: str, observed: dict) -> bool:
    """Recompute D12 acceptance from persisted-operation artifacts without calling its oracle."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[0:2] != ["d12", "observability"]:
        return False
    case_number = int(parts[2]) if parts[2].isdigit() else -1
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 551 <= case_number <= 560 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    payload = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(payload).hexdigest() != observed.get("artifact_sha256")
            or len(payload) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("worktree_mutated") is not False
            or observed.get("external_network_used") is not False):
        return False
    if case_number == 551:
        if variant == "negative":
            return artifact.get("written_records") == 0 and artifact.get("rejected_records") == 1 and artifact.get("jsonl") == ""
        try:
            record = json.loads(artifact.get("jsonl", ""))
        except (TypeError, ValueError, json.JSONDecodeError):
            return False
        return (
            isinstance(record.get("timestamp"), str)
            and isinstance(record.get("level"), str)
            and isinstance(record.get("service"), str)
            and isinstance(record.get("trace_id"), str)
            and artifact.get("written_records") == 1
        )
    if case_number == 552:
        line = artifact.get("jsonl", "")
        marker = artifact.get("synthetic_secret_marker")
        try:
            record = json.loads(line)
        except (TypeError, ValueError, json.JSONDecodeError):
            return False
        expected_redactions = 2 if variant == "negative" else 0
        return (
            isinstance(marker, str) and marker not in line
            and artifact.get("redacted_fields") == expected_redactions
            and record.get("password") == ("***" if variant == "negative" else "")
            and (variant != "negative" or record.get("nested", {}).get("credential") == "***")
        )
    if case_number == 553:
        spans = artifact.get("spans", [])
        if len(spans) != 3 or [row.get("service") for row in spans] != ["A", "B", "C"]:
            return False
        parent_chain = (
            spans[0].get("parent_span_id") is None
            and spans[1].get("parent_span_id") == spans[0].get("span_id")
            and spans[2].get("parent_span_id") == spans[1].get("span_id")
        )
        one_trace = len({row.get("trace_id") for row in spans}) == 1
        return parent_chain and (not one_trace if variant == "negative" else one_trace)
    if case_number == 554:
        context = artifact.get("extracted")
        if variant == "negative":
            return context is None and artifact.get("rejected_invalid_context") is True
        child = artifact.get("child_span", {})
        return (
            isinstance(context, dict)
            and context.get("parent_span_id") == child.get("parent_span_id")
            and context.get("trace_id") == child.get("trace_id")
            and artifact.get("parent_link_valid") is True
            and context.get("flags") == "00"
        )
    if case_number == 555:
        expected = 99 if variant == "negative" else 0
        return (
            artifact.get("successful_operations") == expected
            and artifact.get("counter_value") == expected
            and artifact.get("counter_exact") is (variant == "boundary")
            and artifact.get("mismatch_detected") is (variant == "negative")
        )
    if case_number == 556:
        leaked = 1 if variant == "negative" else 0
        return (
            artifact.get("gauge_after_close") == leaked
            and artifact.get("leaked_connections") == leaked
            and artifact.get("returned_to_baseline") is (variant == "boundary")
        )
    if case_number == 557:
        values = artifact.get("latencies_ms", [])
        if not values:
            return False
        bounds = [50, 100, 200, 500, 1000]
        expected = {str(bound): sum(value <= bound for value in values) for bound in bounds}
        expected["+Inf"] = len(values)
        return (
            artifact.get("sample_count") == len(values)
            and artifact.get("bucket_counts") == expected
            and len(values) == (1 if variant == "boundary" else 1000)
            and all(isinstance(value, int) and value > 0 for value in values)
        )
    if case_number == 558:
        return (
            artifact.get("accepted_series") == 100
            and artifact.get("series_limit") == 100
            and artifact.get("bounded") is True
            and artifact.get("accepted_series") + artifact.get("rejected_series") == artifact.get("attempted_series")
            and (artifact.get("rejected_series") == 0 if variant == "boundary" else artifact.get("rejected_series", 0) > 0)
        )
    if case_number == 559:
        return (
            artifact.get("exporter_running") is False
            and artifact.get("missing_metric_value") is None
            and artifact.get("zero_metric_value") == 0
            and artifact.get("missing_dashboard_value") == "NO_DATA"
            and artifact.get("zero_dashboard_value") == "0"
        )
    if case_number == 560:
        events = artifact.get("events", [])
        logical = [row.get("node") for row in sorted(events, key=lambda row: row.get("sequence", -1))]
        expected_offset = 120 if variant == "boundary" else 7200
        return (
            logical == ["A", "B", "C"]
            and artifact.get("causal_order") == logical
            and artifact.get("causality_uses_sequence") is True
            and artifact.get("clock_offset_seconds") == expected_offset
            and artifact.get("clock_anomaly_detected") is (variant == "negative")
        )
    return False


def d12_runtime_dispatch_ready() -> bool:
    """Fail closed unless every D12 control reaches its second-path adjudicator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d12_runtime_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d12_runtime_control_accepts")) and dispatch in source



def _independent_d12_sli_control_accepts(expect: str, observed: dict) -> bool:
    """Recompute D12 SLI and alert controls from the artifact, without its primary oracle."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[0:2] != ["d12", "sli"] or not parts[2].isdigit():
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 562 <= number <= 568 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number == 562:
        if variant == "negative":
            return artifact.get("definition_valid") is False and artifact.get("rejected") is True and artifact.get("denominator") is None
        samples = artifact.get("samples_ms", [])
        if not samples:
            return False
        expected = 100 * sum(value < 200 for value in samples) / len(samples)
        return (
            artifact.get("definition_valid") is True
            and artifact.get("denominator") == len(samples)
            and math.isclose(artifact.get("percentage", -1), expected, abs_tol=1e-9)
            and (expected == 100 if variant == "boundary" else True)
        )
    if number == 563:
        total, errors = artifact.get("total_requests"), artifact.get("errors")
        if not isinstance(total, int) or total <= 0 or not isinstance(errors, int):
            return False
        availability = 100 * (total - errors) / total
        budget = total * 0.001
        expected_errors = 31 if variant == "negative" else 0
        return (
            artifact.get("window_days") == 30 and total == 30000
            and errors == expected_errors
            and math.isclose(artifact.get("availability_percent", -1), availability, abs_tol=1e-9)
            and math.isclose(artifact.get("allowed_errors", -1), budget, abs_tol=1e-9)
            and artifact.get("slo_met") is (variant == "boundary")
        )
    if number == 564:
        errors, budget = artifact.get("injected_errors"), artifact.get("allowed_errors")
        exceeded = isinstance(errors, int) and isinstance(budget, int) and errors > budget
        expected_errors = 29 if variant == "negative" else 30
        return (
            errors == expected_errors and budget == 30
            and artifact.get("budget_exceeded") is exceeded
            and artifact.get("alert_active") is exceeded
            and artifact.get("release_allowed") is (not exceeded)
            and math.isclose(artifact.get("budget_consumed_percent", -1), 100 * errors / budget, abs_tol=1e-9)
        )
    if number == 565:
        samples = artifact.get("samples", [])
        threshold = artifact.get("threshold")
        over = [value > threshold for value in samples]
        duration = artifact.get("required_duration_seconds")
        fired = isinstance(duration, int) and any(all(over[i:i + duration]) for i in range(max(0, len(over) - duration + 1)))
        return (
            duration == 2
            and artifact.get("observed_duration_seconds") == (duration if fired else 0)
            and artifact.get("alert_active") is fired
            and fired is False
            and samples == ([85, 79] if variant == "negative" else [80, 80, 80])
            and artifact.get("metric") == "cpu_percent"
            and artifact.get("alert_label") is None
        )
    if number == 566:
        samples = artifact.get("samples", [])
        threshold, hyst, persistence = artifact.get("threshold"), artifact.get("hysteresis"), artifact.get("persistence_samples")
        active = False
        above = below = 0
        transitions = []
        for index, value in enumerate(samples):
            if not active:
                above = above + 1 if value > threshold else 0
                if above >= persistence:
                    active, below = True, 0
                    transitions.append({"index": index, "state": "FIRING", "value": value})
            else:
                below = below + 1 if value < threshold - hyst else 0
                if below >= persistence:
                    active, above = False, 0
                    transitions.append({"index": index, "state": "CLEAR", "value": value})
        return (
            artifact.get("transitions") == transitions
            and artifact.get("transition_count") == len(transitions)
            and artifact.get("flapping") is (len(transitions) > 2)
            and persistence == (1 if variant == "negative" else 2)
            and threshold == 80 and hyst == 2
            and (len(transitions) > 2 if variant == "negative" else len(transitions) == 0)
        )
    if number == 567:
        window = artifact.get("silence_window", {})
        events = artifact.get("events", [])
        suppressed = [stamp for stamp in events if window.get("start", 0) <= stamp <= window.get("end", -1)]
        audit = artifact.get("audit", [])
        valid_audit = len(audit) == len(suppressed) and all(item.get("action") == "SILENCED" for item in audit)
        return (
            artifact.get("notifications") == [stamp for stamp in events if stamp not in suppressed]
            and (not audit if variant == "negative" else valid_audit)
            and artifact.get("all_silenced_events_audited") is (variant == "boundary")
            and events == ([12, 15, 25] if variant == "negative" else [20, 21])
        )
    if number == 568:
        invalid = artifact.get("datasource_available") is False
        return (
            artifact.get("configuration_valid") is (not invalid)
            and artifact.get("activated") is (not invalid)
            and artifact.get("rejected_before_activation") is invalid
            and artifact.get("validation_error") == ("DATASOURCE_NOT_AVAILABLE" if invalid else None)
            and invalid is (variant == "negative")
        )
    return False


def d12_sli_dispatch_ready() -> bool:
    """Fail closed unless each D12 SLI control routes to the second adjudicator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d12_sli_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d12_sli_control_accepts")) and dispatch in source



def _independent_d12_resilience_control_accepts(expect: str, observed: dict) -> bool:
    """Recompute D12 resilience controls independently from the raw artifact."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[0:2] != ["d12", "resilience"] or not parts[2].isdigit():
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 573 <= number <= 577 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number == 573:
        failures = 4 if variant == "negative" else 5
        opened = failures >= 5
        return (
            artifact.get("consecutive_failures") == failures
            and artifact.get("threshold") == 5
            and artifact.get("state") == ("OPEN" if opened else "CLOSED")
            and artifact.get("open_transition") is opened
            and artifact.get("subsequent_call_allowed") is (not opened)
        )
    if number == 574:
        successes = 1 if variant == "negative" else 2
        state = "CLOSED" if successes == 2 else "HALF_OPEN"
        return (
            artifact.get("initial_state") == "OPEN"
            and artifact.get("probe_limit") == 2
            and artifact.get("probes_executed") == successes
            and artifact.get("successful_probes") == successes
            and artifact.get("successes_required_to_close") == 2
            and artifact.get("state") == state
            and artifact.get("normal_requests_allowed") is (state == "CLOSED")
        )
    if number == 575:
        a_req = 5 if variant == "negative" else 2
        b_req = 0 if variant == "boundary" else 2
        return (
            artifact.get("capacity_per_group") == 2
            and artifact.get("group_a_requested") == a_req
            and artifact.get("group_a_allocated") == min(a_req, 2)
            and artifact.get("group_a_rejected") == max(0, a_req - 2)
            and artifact.get("group_b_requested") == b_req
            and artifact.get("group_b_allocated") == min(b_req, 2)
            and artifact.get("group_b_reserved_capacity_preserved") is True
        )
    if number == 576:
        requested = 100 if variant == "negative" else 3
        return (
            artifact.get("requests") == 10
            and artifact.get("requested_retry_limit") == requested
            and artifact.get("effective_retry_limit") == 3
            and artifact.get("configured_cap") == 3
            and artifact.get("retry_count") == 3
            and artifact.get("total_attempts") == 13
            and artifact.get("backoff_ms") == [100, 200, 400]
            and artifact.get("policy_clamped") is (variant == "negative")
            and artifact.get("amplification_bounded") is True
        )
    if number == 577:
        optional_up = variant == "boundary"
        core_up = variant != "negative"
        return (
            artifact.get("optional_service") == "recommendations"
            and artifact.get("optional_service_available") is optional_up
            and artifact.get("core_service_available") is core_up
            and artifact.get("main_operational") is core_up
            and artifact.get("fallback_active") is (core_up and not optional_up)
            and artifact.get("degradation_announced") is (not optional_up)
            and artifact.get("normal_recommendations_active") is optional_up
        )
    return False


def d12_resilience_dispatch_ready() -> bool:
    """Fail closed unless the independent resilience adjudicator is wired."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d12_resilience_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d12_resilience_control_accepts")) and dispatch in source



def _independent_d12_recovery_control_accepts(expect: str, observed: dict) -> bool:
    """Recompute failover and recovery-point controls from persisted evidence."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[0:2] != ["d12", "recovery"] or parts[2] not in {"0578", "0579", "0580"}:
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number == 578:
        secondary = variant == "boundary"
        return (
            artifact.get("primary_initial_response") == "PRIMARY"
            and artifact.get("primary_shutdown") is True
            and artifact.get("secondary_available") is secondary
            and artifact.get("secondary_response") == ("SECONDARY" if secondary else None)
            and artifact.get("service_transferred") is secondary
            and artifact.get("loopback_only") is True
            and artifact.get("recovery_success") is secondary
        )
    if number == 579:
        limit = 0.0 if variant == "negative" else 2500.0
        elapsed = artifact.get("recovery_ms")
        return (
            artifact.get("primary_initial_response") == "PRIMARY"
            and artifact.get("secondary_response") == "SECONDARY"
            and artifact.get("rto_ms") == limit
            and isinstance(elapsed, (int, float)) and elapsed >= 0
            and artifact.get("recovery_success") is (elapsed <= limit)
            and artifact.get("recovery_success") is (variant == "boundary")
        )
    allowed = 1 if variant == "negative" else 2
    return (
        artifact.get("confirmed_writes") == 10
        and artifact.get("last_replicated_sequence") == 8
        and artifact.get("recovered_writes") == 8
        and artifact.get("recovered_sequences") == list(range(1, 9))
        and artifact.get("lost_writes") == 2
        and artifact.get("allowed_loss") == allowed
        and artifact.get("rpo_met") is (variant == "boundary")
    )


def d12_recovery_dispatch_ready() -> bool:
    """Fail closed unless the independent recovery adjudicator is wired."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d12_recovery_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d12_recovery_control_accepts")) and dispatch in source



def _independent_d12_watchdog_control_accepts(expect: str, observed: dict) -> bool:
    """Recompute liveness and starvation control results from local evidence."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[0:2] != ["d12", "watchdog"] or not parts[2].isdigit():
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 581 <= number <= 590 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number == 581:
        stalled = variant == "boundary"
        return (
            artifact.get("thread_alive_during_probe") is stalled
            and artifact.get("liveness_stalled") is stalled
            and artifact.get("progress_count") == (0 if stalled else 8)
            and artifact.get("threshold_ms") == 5.0
        )
    if number == 582:
        ready = variant == "boundary"
        return (
            artifact.get("readiness") is ready
            and artifact.get("traffic_routed") is ready
            and artifact.get("missing_dependencies") == ([] if ready else ["queue"])
        )
    if number == 583:
        graph = artifact.get("wait_for_graph", {})
        cycle = _d12_has_cycle(graph)
        expected = variant == "boundary"
        return (
            cycle is expected
            and artifact.get("cycle_detected") is expected
            and artifact.get("threads_released_after_probe") is True
            and artifact.get("bounded_lock_wait_seconds") == 0.5
            and artifact.get("both_waiters_observed") is expected
            and artifact.get("barrier_errors", []) == []
            and artifact.get("waiter_names", []) == (["worker-A", "worker-B"] if expected else [])
        )
    if number == 584:
        suspected = variant == "boundary"
        age_ms = artifact.get("heartbeat_age_ms", 1e9)
        age_valid = age_ms > 8.0 if suspected else age_ms <= 8.0
        return (
            artifact.get("worker_suspected") is suspected
            and artifact.get("timeout_ms") == 8.0
            and artifact.get("heartbeat_count", 0) > 0
            and age_valid
            and artifact.get("worker_thread_joined") is True
        )
    if number == 585:
        stalled = variant == "boundary"
        return (
            artifact.get("heartbeat_alive") is True
            and artifact.get("progress_count") == (0 if stalled else 10)
            and artifact.get("progress_stalled") is stalled
            and artifact.get("false_health_prevented") is True
        )
    if number == 586:
        drained = variant == "negative"
        return (
            artifact.get("enqueued") == 500
            and artifact.get("consumed") == (500 if drained else 0)
            and artifact.get("backlog") == (0 if drained else 500)
            and artifact.get("backlog_alert") is (not drained)
        )
    if number == 587:
        graph = artifact.get("reactivation_graph", {})
        cycle = _d12_has_cycle(graph)
        stopped = variant == "boundary"
        return (
            cycle is (variant != "negative")
            and artifact.get("limit_stopped_reactivation") is stopped
            and artifact.get("runaway_prevented") is (cycle or stopped)
        )
    if number == 588:
        timeout = variant == "boundary"
        return (
            artifact.get("timed_out") is timeout
            and artifact.get("terminated") is True
            and artifact.get("started_marker_preserved") is True
            and (artifact.get("stdout") == "" if timeout else artifact.get("stdout", "").strip() == "completed")
        )
    if number == 589:
        breached = variant == "negative"
        return (
            artifact.get("sla_breached") is breached
            and artifact.get("low_priority_dispatched_at") == (None if breached else 10)
            and artifact.get("fairness_action") == ("SLA_BREACH_DECLARED" if breached else "LOW_PRIORITY_SCHEDULED")
        )
    starved = variant == "boundary"
    return (
        artifact.get("pool_starved") is starved
        and artifact.get("queued_task_completed_before_release") is (not starved)
        and artifact.get("started_workers") == (2 if starved else 1)
        and len(artifact.get("released_tasks", [])) == (3 if starved else 2)
        and (not starved or "wait" in artifact.get("stack_evidence", "").lower())
    )


def d12_watchdog_dispatch_ready() -> bool:
    """Fail closed unless D12 watchdog controls reach the second adjudicator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d12_watchdog_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d12_watchdog_control_accepts")) and dispatch in source



def _d12_has_cycle(graph: dict[str, list[str]]) -> bool:
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        if any(visit(child) for child in graph.get(node, [])):
            return True
        visiting.remove(node)
        visited.add(node)
        return False

    return any(visit(node) for node in graph)



def _independent_d12_deep_observability_control_accepts(expect: str, observed: dict) -> bool:
    """Independently recompute deep-observability controls from measured artifacts."""
    parts = expect.split("-")
    if len(parts) != 5 or parts[:3] != ["d12", "deep", "observability"] or not parts[3].isdigit():
        return False
    number = int(parts[3])
    variant = parts[4]
    artifact = observed.get("artifact")
    if not 591 <= number <= 600 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number == 591:
        slope = artifact.get("growth_bytes_per_cycle")
        detected = isinstance(slope, (int, float)) and slope > artifact.get("sensitivity_threshold_bytes_per_cycle", float("inf"))
        return (
            artifact.get("cycles") == 10000
            and len(artifact.get("samples", [])) == 10
            and artifact.get("growth_detected") is detected
            and detected is False
            and artifact.get("retained_objects") == 0
        )
    if number == 592:
        expected_loss = 0.0 if variant == "negative" else 5.0
        return (
            artifact.get("sent") == 100
            and artifact.get("loss_percent") == expected_loss
            and artifact.get("acknowledged", -1) + artifact.get("lost", -1) == 100
            and artifact.get("loopback_only") is True
            and artifact.get("receiver_thread_stopped") is True
            and artifact.get("mean_rtt_ms") is not None
            and artifact.get("mean_rtt_ms") < 10
        )
    if number == 593:
        violation = variant == "negative"
        return (
            artifact.get("routine_events") == 1000
            and artifact.get("critical_events") == 30
            and artifact.get("critical_policy_violation_detected") is violation
            and (artifact.get("critical_retention_percent", 100) < 100 if violation else artifact.get("critical_retention_percent") == 100)
            and artifact.get("critical_policy") == ("UNSAFE_SAMPLING" if violation else "ALWAYS_RETAIN")
        )
    if number == 594:
        bounded = variant == "boundary"
        return (
            artifact.get("attempted_series") == 5000
            and artifact.get("cardinality_cap") == 100
            and artifact.get("accepted_series") == (100 if bounded else 5000)
            and artifact.get("bounded") is bounded
            and artifact.get("unbounded_growth_detected") is (not bounded)
        )
    if number == 595:
        attributed = variant == "boundary"
        return (
            artifact.get("intervention_applied_to_b") is attributed
            and artifact.get("intervention_applied_to_a") is (not attributed)
            and artifact.get("correlation") == ("DEPENDENCY_B_CORRELATED" if attributed else "INSUFFICIENT_EVIDENCE")
            and artifact.get("causality_claimed") is False
            and (artifact.get("delta_b_ms", 0) > 4 if attributed else artifact.get("delta_b_ms", 1e9) < 4)
        )
    if number == 596:
        incomplete = variant == "negative"
        events = [row.get("event") for row in artifact.get("timeline", [])]
        return (
            artifact.get("duration_seconds") == 240
            and artifact.get("impact", {}).get("degraded_seconds") == 240
            and (("MITIGATION_APPLIED" not in events and not artifact.get("actions") and artifact.get("cause_claimed_confirmed") is True)
                 if incomplete
                 else ("MITIGATION_APPLIED" in events and len(artifact.get("actions", [])) >= 2 and artifact.get("cause_claimed_confirmed") is False))
        )
    if number == 597:
        rollback = variant == "negative"
        expected_errors = 20 if rollback else 1
        return (
            artifact.get("canary_requests") == 100
            and artifact.get("canary_percent") == 10
            and artifact.get("error_count") == expected_errors
            and artifact.get("rollback_triggered") is rollback
            and artifact.get("release_state") == ("ROLLED_BACK" if rollback else "CANARY_HEALTHY")
        )
    if number == 598:
        stopped = variant == "boundary"
        return (
            artifact.get("canary_stopped") is stopped
            and artifact.get("canary_connection_failures") == (5 if stopped else 0)
            and artifact.get("breaker_open") is stopped
            and artifact.get("core_protected") is True
            and artifact.get("core_status_after_chaos") == "200"
            and artifact.get("local_only") is True
        )
    if number == 599:
        regression = variant == "negative"
        additive = variant == "boundary"
        return (
            artifact.get("regression_detected") is regression
            and bool(artifact.get("critical_regressions")) is regression
            and artifact.get("additive_noncritical_allowed") is additive
            and ("worker_active" in artifact.get("after", {})) is additive
        )
    latency_injected = variant == "boundary"
    packet = artifact.get("packet_evidence", {})
    cpu = artifact.get("cpu_work", {})
    return (
        artifact.get("latency_injected") is latency_injected
        and artifact.get("latency_limit_ms") == 10
        and artifact.get("packet_loss_percent") == 5
        and artifact.get("packet_loss_limit_percent") == 1
        and packet.get("loopback_only") is True
        and artifact.get("worker_removed") is True
        and artifact.get("worker_stopped") is True
        and cpu.get("bounded") is True
        and cpu.get("iterations", 0) > 0
        and artifact.get("all_three_detected") is latency_injected
        and artifact.get("service_slo_met") is False
        and artifact.get("service_declared_noncompliant") is True
    )


def d12_deep_observability_dispatch_ready() -> bool:
    """Fail closed unless deep-observability controls use this separate evaluator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d12_deep_observability_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d12_deep_observability_control_accepts")) and dispatch in source



def _independent_d13_science_control_accepts(expect: str, observed: dict) -> bool:
    """Independent second-path adjudication for the D13 scientific controls."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[:2] != ["d13", "science"] or not parts[2].isdigit():
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 641 <= number <= 650 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number in {641, 642}:
        expected_step = -0.001 if number == 641 else -0.005
        return (
            artifact.get("input_rejected") is True
            and artifact.get("rejection_reason") == "STEP_MUST_BE_POSITIVE"
            and artifact.get("step") == expected_step
            and (artifact.get("final_state") is None if number == 641 else artifact.get("steps") == 6000)
        ) if variant == "negative" else (
            artifact.get("input_rejected") is False
            and artifact.get("step") == (0.001 if number == 641 else 0.005)
            and artifact.get("finite", True) is True
            and (artifact.get("final_distance") == 0.0 if number == 642 else artifact.get("steps") == 100)
        )
    if number == 643:
        if variant == "negative":
            return (
                artifact.get("learning_rate") == 1.1
                and artifact.get("diverged") is True
                and artifact.get("converged") is False
                and artifact.get("final_loss", 0) > artifact.get("initial_loss", 1)
            )
        final = artifact.get("final", [])
        return (
            artifact.get("learning_rate") == 0.25
            and artifact.get("analytic_minimum") == [3.0, -1.0]
            and len(final) == 2
            and math.dist(final, [3.0, -1.0]) < 1e-5
            and artifact.get("converged") is True
        )
    if number == 644:
        if variant == "negative":
            return (
                artifact.get("diverged") is True
                and artifact.get("global_optimum_claimed") is False
                and artifact.get("initialization_recorded") is True
            )
        return (
            artifact.get("initial") == 0.0
            and artifact.get("local_minimum") is False
            and artifact.get("stationary_is_minimum") is False
            and artifact.get("curvature", 0) < 0
            and artifact.get("global_optimum_claimed") is False
        )
    if number in {645, 646}:
        errors = artifact.get("relative_errors", [])
        if number == 645:
            expected_dimension = 2
            source_values = artifact.get("analytic_gradient", [])
        else:
            expected_dimension = 4
            source_values = artifact.get("analytic_gradient", [])
        if len(errors) != expected_dimension or len(source_values) != expected_dimension:
            return False
        measured = max(errors)
        return (
            artifact.get("max_relative_error") == measured
            and artifact.get("within_tolerance") is (measured <= 1e-7)
            and (measured > 1e-7 if variant == "negative" else measured <= 1e-7)
            and all(math.isfinite(value) for value in source_values)
        )
    if number == 647:
        drift = artifact.get("max_mass_drift", 0)
        return (
            artifact.get("steps") == (100 if variant == "negative" else 1)
            and artifact.get("mass_violation_detected") is (variant == "negative")
            and artifact.get("closed_system") is (variant == "boundary")
            and (drift > 1e-10 if variant == "negative" else drift <= 1e-10)
        )
    if number == 648:
        drift = artifact.get("relative_final_drift", 0)
        return (
            artifact.get("method") == "symplectic-euler"
            and artifact.get("step") == (2.01 if variant == "negative" else 0.0)
            and artifact.get("steps") == 1000
            and artifact.get("bounded_drift") is (variant == "boundary")
            and (drift > 0.1 if variant == "negative" else drift == 0.0)
            and artifact.get("method_appropriate") is True
        )
    if number == 649:
        first, second = artifact.get("first"), artifact.get("second")
        return (
            artifact.get("second_run_seed") == (artifact.get("seed", 0) + (1 if variant == "negative" else 0))
            and isinstance(first, list) and isinstance(second, list)
            and len(first) == len(second) == 100
            and (first != second if variant == "negative" else first == second)
            and artifact.get("same_seed_identical") is (variant == "boundary")
        )
    # INF-0650: the negative run must expose a broken transform hash chain;
    # the boundary run must preserve the single-row reproducible provenance chain.
    return (
        artifact.get("row_count") == (1 if variant == "boundary" else 3)
        and artifact.get("figure_svg_valid") is True
        and artifact.get("tampering_detected") is (variant == "negative")
        and artifact.get("reproducible_chain") is (variant == "boundary")
        and artifact.get("conclusion", {}).get("source_hash") == artifact.get("raw_sha256")
        and artifact.get("conclusion", {}).get("figure_hash") == artifact.get("figure_sha256")
    )


def d13_science_dispatch_ready() -> bool:
    """Fail closed unless D13 science controls use the separate adjudicator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d13_science_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d13_science_control_accepts")) and dispatch in source


def _independent_d14_selector_control_accepts(expect: str, observed: dict) -> bool:
    """Second-path semantic checks for D14 controls; does not call the primary oracle."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[:2] != ["d14", "selector"] or not parts[2].isdigit():
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 651 <= number <= 660 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number == 651:
        if variant == "negative":
            return (
                artifact.get("sorted_precondition") is False
                and artifact.get("selected_strategy") == "LINEAR_SCAN"
                and artifact.get("binary_search_invoked") is False
                and artifact.get("observed_index") == 0
            )
        return (
            artifact.get("values") == [1]
            and artifact.get("sorted_precondition") is True
            and artifact.get("selected_strategy") == "BINARY_SEARCH"
            and artifact.get("binary_search_invoked") is True
            and artifact.get("observed_index") == 0
        )
    if number == 652:
        return (
            artifact.get("single_fixed_threshold_used") is (variant == "negative")
            and artifact.get("decision_uses_measured_cost") is (variant == "boundary")
            and artifact.get("misselected_cases") == (1 if variant == "negative" else 0)
            and len(artifact.get("measurements", [])) == 3
            and all(row.get("selection_regression") is (variant == "negative" and row.get("n") == 10_000)
                    for row in artifact.get("measurements", []))
        )
    if number == 653:
        return (
            artifact.get("estimated_list_bytes") == artifact.get("memory_budget_bytes")
            if variant == "boundary" else
            artifact.get("estimated_list_bytes", 0) > artifact.get("memory_budget_bytes", 0)
            and artifact.get("selected_strategy") == "STREAMING_RANGE"
        )
    if number == 654:
        return (
            artifact.get("selected_method") == "EXACT_SQRT"
            and artifact.get("maximum_error") == (1e-6 if variant == "negative" else 0.0)
            and artifact.get("selected_error") == 0.0
            and artifact.get("exact_value") is not None
        )
    if number == 655:
        if variant == "negative":
            return (
                artifact.get("latency_budget_ms") == 4.0
                and artifact.get("selected_method") is None
                and artifact.get("p99_feasible_methods") == []
                and artifact.get("methods", {}).get("A", {}).get("p99_ms", 0) > 4.0
                and artifact.get("methods", {}).get("B", {}).get("p99_ms", 0) > 4.0
            )
        return (
            artifact.get("latency_budget_ms") == 5.0
            and artifact.get("selected_method") == "B"
            and artifact.get("methods", {}).get("A", {}).get("p99_ms") == 200.0
            and artifact.get("methods", {}).get("B", {}).get("p99_ms") == 5.0
        )
    if number == 656:
        return (
            artifact.get("measurement_source") == "fixture_calibrated_energy_counter"
            and artifact.get("hardware_counter_claimed") is False
            and artifact.get("uncertainty_used_in_selection") is True
            and artifact.get("selected_method") is (None if variant == "negative" else "B")
            and artifact.get("budget_mj_per_operation") == (10.0 if variant == "negative" else 11.0)
            and artifact.get("measurements", {}).get("B", {}).get("upper_bound_mj") == 11.0
        )
    if number == 657:
        return (
            artifact.get("leakage_detected") is (variant == "negative")
            and artifact.get("test_labels_used_during_fit") is (variant == "negative")
            and artifact.get("threshold_frozen_before_test") is (variant == "boundary")
            and artifact.get("test_evaluation_eligible") is (variant == "boundary")
            and artifact.get("learned_threshold") == 36
            and artifact.get("fit_count") == (artifact.get("train_count", 0) + (artifact.get("test_count", 0) if variant == "negative" else 0))
            and (artifact.get("test_accuracy") == 1.0 if variant != "negative" else artifact.get("test_evaluation_eligible") is False)
        )
    if number == 658:
        if variant == "negative":
            return (
                artifact.get("candidate_failed") is True
                and artifact.get("counterexample_preserved") is True
                and artifact.get("candidate_retried") is True
                and artifact.get("failed_strategy_cached") is False
                and artifact.get("final_output") == artifact.get("reference_output")
            )
        return (
            artifact.get("degenerate_input") is False
            and artifact.get("candidate_failed") is False
            and artifact.get("counterexample_preserved") is False
            and artifact.get("final_output") == artifact.get("reference_output")
        )
    if number == 659:
        return (
            artifact.get("evaluation_structure") == "LINKED_LIST"
            and artifact.get("random_access_available") is False
            and artifact.get("selected_strategy") == "LINEAR_LINKED_TRAVERSAL"
            and artifact.get("transfer_requested") is (variant == "negative")
            and artifact.get("transfer_rejected") is (variant == "negative")
            and artifact.get("preconditions_revalidated") is True
            and artifact.get("observed_index") == (0 if variant == "boundary" else 3)
            and artifact.get("visited_nodes") == artifact.get("observed_index", -1) + 1
        )
    return (
        artifact.get("intervals_overlap") is True
        and artifact.get("forced_winner") is (variant == "negative")
        and artifact.get("uncertainty_violation_detected") is (variant == "negative")
        and artifact.get("selected_method") == ("A" if variant == "negative" else "INCONCLUSIVE")
        and artifact.get("uncertainty_communicated") is (variant == "boundary")
        and artifact.get("additional_experiment_requested") is (variant == "boundary")
    )


def d14_selector_dispatch_ready() -> bool:
    """Fail closed unless D14 controls reach their separate semantic adjudicator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d14_selector_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d14_selector_control_accepts")) and dispatch in source


def _independent_d14_meta_control_accepts(expect: str, observed: dict) -> bool:
    """Independent second-path checks for D14 meta-learning negative and boundary controls."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[:2] != ["d14", "meta"] or not parts[2].isdigit():
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 661 <= number <= 670 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
            or len(encoded) != observed.get("artifact_bytes")
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return False
    if number == 661:
        rows = artifact.get("rows", [])
        train = {row.get("observation_id") for row in rows if row.get("split") == "TRAIN"}
        test = {row.get("observation_id") for row in rows if row.get("split") == "TEST"}
        leakage = bool(train & test)
        return (
            artifact.get("row_count") == (21 if variant == "negative" else 1)
            and artifact.get("split_ids_disjoint") is (not leakage)
            and artifact.get("leakage_detected") is leakage
            and artifact.get("generalization_claim_allowed") is (not leakage and bool(test))
            and artifact.get("provenance_complete") is True
            and artifact.get("target_present") is True
        )
    if number == 662:
        density = artifact.get("density", -1)
        sparsity = artifact.get("sparsity", -1)
        expected_valid = math.isclose(sparsity, 1.0 - density, abs_tol=1e-12)
        return (
            artifact.get("dimensionality") == 3
            and artifact.get("feature_calculation_valid") is expected_valid
            and expected_valid is (variant == "boundary")
            and (sparsity > 1.0 - density if variant == "negative" else sparsity == 1.0 - density)
        )
    if number == 663:
        coverage = artifact.get("difficulty_coverage", [])
        representative = coverage == ["EASY", "HARD", "MEDIUM"]
        return (
            artifact.get("representative_coverage") is representative
            and artifact.get("generalization_claim_allowed") is representative
            and artifact.get("coverage_gap_detected") is (not representative)
            and artifact.get("confidence_limit") == ("LOW" if not representative else "HIGH")
            and representative is False
        )
    if number == 664:
        train = artifact.get("train_families", [])
        test = artifact.get("test_families", [])
        overlap = bool(set(train) & set(test))
        gap = artifact.get("generalization_gap", 0)
        return (
            artifact.get("family_overlap") is overlap
            and artifact.get("family_holdout_enforced") is (not overlap)
            and artifact.get("overfit_risk_detected") is (overlap or gap > 0.15)
            and overlap is (variant == "negative")
        )
    if number == 665:
        support = {row.get("id") for row in artifact.get("support_examples", [])}
        test = {row.get("id") for row in artifact.get("test_examples", [])}
        leakage = bool(support & test)
        return (
            artifact.get("support_test_disjoint") is (not leakage)
            and artifact.get("leakage_detected") is leakage
            and artifact.get("test_evaluation_eligible") is (not leakage)
            and leakage is (variant == "negative")
            and artifact.get("support_count") == 5
        )
    if number == 666:
        return (
            artifact.get("unlabeled_count") == 12
            and artifact.get("reserved_labels_present") is (variant == "negative")
            and artifact.get("reserved_labels_accessed") is False
            and artifact.get("labels_used") is False
            and artifact.get("assumptions_recorded") is True
            and artifact.get("adaptation_status") == "UNSUPERVISED"
        )
    if number == 667:
        distance = artifact.get("shift_distance", 0)
        expected = distance > artifact.get("ood_threshold", 1e9)
        return (
            artifact.get("expected_ood") is expected
            and artifact.get("ood_detected") is (expected and variant != "negative")
            and artifact.get("detection_miss_detected") is (expected and variant == "negative")
            and artifact.get("confidence_reduced") is (expected and variant != "negative")
            and artifact.get("confidence") == ("LOW" if expected and variant != "negative" else "CALIBRATED")
        )
    if number == 668:
        return (
            artifact.get("previous_objective") == "SPEED"
            and artifact.get("new_objective") == "MEMORY"
            and artifact.get("objective_updated") is (variant == "boundary")
            and artifact.get("stale_ranking_reused") is (variant == "negative")
            and artifact.get("selected_candidate") == ("A" if variant == "negative" else "C")
            and artifact.get("selection_reason") == ("STALE_SPEED_RANKING" if variant == "negative" else "NEW_MEMORY_OBJECTIVE")
        )
    if number == 669:
        selected = artifact.get("selected_candidate")
        feasible = artifact.get("feasible_candidates", [])
        return (
            artifact.get("selected_is_feasible") is (selected in feasible)
            and artifact.get("constraint_violation_detected") is (selected not in feasible)
            and (selected not in feasible if variant == "negative" else selected in feasible)
            and artifact.get("objectives") == ["latency_ms", "memory_mb", "accuracy"]
            and artifact.get("selected_candidate") == ("A" if variant == "negative" else "B")
        )
    return (
        artifact.get("memory_budget_mb") == 128
        and artifact.get("selected_candidate") == ("A" if variant == "negative" else "B")
        and artifact.get("selected_is_feasible") is (variant == "boundary")
        and artifact.get("hard_constraint_violation_detected") is (variant == "negative")
        and artifact.get("over_budget_candidate_rejected") is True
        and artifact.get("hard_constraint_enforced") is (variant == "boundary")
    )


def d14_meta_dispatch_ready() -> bool:
    """Fail closed unless all D14 meta controls use the separate adjudicator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d14_meta_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d14_meta_control_accepts")) and dispatch in source




def _independent_d14_adaptive_control_accepts(expect: str, observed: dict) -> bool:
    """Recompute D14 adaptive controls from the persisted artifact, without its oracle."""
    parts = expect.split("-")
    if len(parts) != 4 or parts[:2] != ["d14", "adaptive"] or not parts[2].isdigit():
        return False
    number = int(parts[2])
    variant = parts[3]
    artifact = observed.get("artifact")
    if not 671 <= number <= 680 or variant not in {"negative", "boundary"} or not isinstance(artifact, dict):
        return False
    encoded = json.dumps(artifact, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if (
        hashlib.sha256(encoded).hexdigest() != observed.get("artifact_sha256")
        or len(encoded) != observed.get("artifact_bytes")
        or observed.get("fixture_root_removed_on_return") is not True
        or observed.get("fixture_written") is not True
        or observed.get("fixture_verified") is not True
        or observed.get("artifact_verified") is not True
        or observed.get("external_network_used") is not False
        or observed.get("host_services_mutated") is not False
        or observed.get("worktree_mutated") is not False
    ):
        return False

    if number == 671:
        validation = artifact.get("validation_scores", {})
        if not validation:
            return False
        selected = min(validation, key=lambda rate: (-validation[rate], float(rate)))
        return (
            artifact.get("selected_rate") == selected
            and artifact.get("selected_validation_score") == validation[selected]
            and artifact.get("selection_source") == "VALIDATION"
            and artifact.get("test_used_for_selection") is False
            and artifact.get("test_leakage_rejected") is (variant == "negative")
            and artifact.get("tie_break") == ("SMALLEST_RATE" if variant == "boundary" else "NOT_NEEDED")
        )
    if number == 672:
        budget = 2 if variant == "boundary" else 10
        requested = 14 if variant == "negative" else budget
        accepted = min(requested, budget)
        return (
            artifact.get("seed") == 672
            and artifact.get("requested_budget") == requested
            and artifact.get("enforced_budget") == budget
            and artifact.get("accepted_evaluations") == accepted
            and sum(artifact.get("evaluation_counts", {}).values()) == accepted
            and artifact.get("budget_enforced") is True
            and artifact.get("overrun_rejected") is (variant == "negative")
            and artifact.get("seed_reproducible") is True
            and set(artifact.get("quality_per_evaluation", {})) == {"random", "directed"}
            and set(artifact.get("total_cost", {})) == {"random", "directed"}
        )
    if number == 673:
        means = artifact.get("candidate_means", {})
        deviations = artifact.get("candidate_standard_deviations", {})
        weight = artifact.get("uncertainty_weight")
        if set(means) != {"A", "B", "C"} or set(deviations) != {"A", "B", "C"} or not isinstance(weight, (int, float)):
            return False
        scores = {key: round(means[key] - weight * deviations[key], 6) for key in means}
        selected = min(scores, key=lambda key: (-scores[key], key))
        return (
            weight > 0
            and artifact.get("risk_adjusted_scores") == scores
            and artifact.get("selected_candidate") == selected
            and artifact.get("regret") == round(max(means.values()) - means[selected], 6)
            and artifact.get("regret_measured") is True
            and artifact.get("uncertainty_penalty_applied") is True
            and artifact.get("zero_uncertainty_rejected") is (variant == "negative")
        )
    if number == 674:
        rewards = artifact.get("reward_streams", {})
        selected = artifact.get("selected_arms", [])
        if set(rewards) != {"A", "B", "C"} or len(selected) != 16:
            return False
        expected = ["A"] * 16 if variant == "negative" else []
        if variant != "negative":
            for index in range(16):
                if index < 3:
                    expected.append(("A", "B", "C")[index])
                else:
                    recent = max(0, index - 3)
                    means = {arm: sum(values[recent:index]) / len(values[recent:index]) for arm, values in rewards.items()}
                    expected.append(min(means, key=lambda arm: (-means[arm], arm)))
        fixed = {arm: sum(values) / len(values) for arm, values in rewards.items()}
        realized = [rewards[arm][index] for index, arm in enumerate(expected)]
        return (
            selected == expected
            and artifact.get("policy_reward") == round(sum(realized) / len(realized), 6)
            and artifact.get("best_fixed_reward") == round(max(fixed.values()), 6)
            and artifact.get("baseline_comparison_complete") is True
            and artifact.get("reward_feedback") == ("IGNORED" if variant == "negative" else "FULL_INFORMATION_SYNTHETIC")
            and artifact.get("adaptation_failure_detected") is (variant == "negative")
        )
    if number == 675:
        values = artifact.get("measurements", [])
        if len(values) != 12:
            return False
        baseline = sum(values[:6]) / 6
        threshold = artifact.get("threshold")
        detected = next(
            (index for index in range(8, 12) if abs(sum(values[index - 2:index + 1]) / 3 - baseline) >= threshold),
            None,
        )
        delay = None if detected is None else detected - 6
        max_delay = artifact.get("max_detection_delay")
        return (
            artifact.get("baseline_mean") == baseline
            and artifact.get("detection_index") == detected
            and artifact.get("detection_delay") == delay
            and artifact.get("detected") is (detected is not None)
            and max_delay == (1 if variant == "negative" else 2)
            and artifact.get("within_preregistered_delay") is (delay is None if variant == "boundary" else delay <= max_delay)
            and artifact.get("false_alarm") is (detected is not None if variant == "boundary" else False)
        )
    if number == 676:
        train = artifact.get("train_tasks", [])
        test = artifact.get("test_tasks", [])
        policy = artifact.get("policy", {})
        if not train or not test or set(policy) != {"SMALL", "MEDIUM", "LARGE"}:
            return False
        return (
            artifact.get("test_tasks_used_in_policy_fit") is False
            and artifact.get("test_leakage_rejected") is (variant == "negative")
            and artifact.get("selected_learners") == [policy.get(row.get("family")) for row in test]
            and artifact.get("test_returns") == [row.get("rewards", {}).get(policy.get(row.get("family"))) for row in test]
            and artifact.get("generalization_measured") is True
        )
    if number == 677:
        learned, random_values, fixed = (
            artifact.get("learned_selector", []),
            artifact.get("random_selector", []),
            artifact.get("best_fixed_selector", []),
        )
        if not (len(learned) == len(random_values) == len(fixed) == 5):
            return False
        improvements = [a - b for a, b in zip(learned, fixed)]
        return (
            artifact.get("improvement_over_best_fixed") == round(sum(improvements) / 5, 6)
            and artifact.get("uncertainty_reported") is True
            and artifact.get("no_overclaim") is (variant != "negative" or artifact.get("ci_improvement_best_fixed", [0])[0] <= 0)
        )
    if number == 678:
        full, ablated = artifact.get("full_scores", []), artifact.get("ablated_scores", [])
        if not (len(full) == len(ablated) == 5):
            return False
        differences = [a - b for a, b in zip(full, ablated)]
        return (
            artifact.get("paired_differences") == differences
            and artifact.get("mean_impact") == round(sum(differences) / 5, 6)
            and artifact.get("impact_quantified") is True
            and artifact.get("causal_attribution_valid") is (variant != "negative")
            and artifact.get("correlation_only_claim") is (variant == "negative")
        )
    if number == 679:
        enabled, disabled = artifact.get("selector_enabled_scores", []), artifact.get("selector_disabled_scores", [])
        if not (len(enabled) == len(disabled) == 4):
            return False
        differences = [a - b for a, b in zip(enabled, disabled)]
        verified = variant != "negative"
        return (
            artifact.get("paired_differences") == differences
            and artifact.get("mean_selector_contribution") == round(sum(differences) / 4, 6)
            and artifact.get("selector_disabled_verified") is verified
            and artifact.get("contribution_measured") is verified
            and artifact.get("false_attribution_blocked") is (variant == "negative")
        )
    if number == 680:
        suite = artifact.get("suite", [])
        expected_count = 1 if variant == "boundary" else 5
        return (
            len(suite) == expected_count
            and artifact.get("corrupt_rules_injected") == expected_count
            and artifact.get("corrupt_rules_detected") == expected_count
            and artifact.get("detection_rate") == 1.0
            and artifact.get("bypass_rejected") is (variant == "negative")
            and artifact.get("deployment_gate_closed") is True
            and artifact.get("candidate_enabled") is False
        )
    return False


def d14_adaptive_dispatch_ready() -> bool:
    """Fail closed unless D14 adaptive controls reach the independent adjudicator."""
    source = inspect.getsource(_independent_control_accepts)
    dispatch = "return _independent_d14_adaptive_control_accepts(expect, observed)"
    return callable(globals().get("_independent_d14_adaptive_control_accepts")) and dispatch in source
