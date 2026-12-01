import hashlib
import json
from pathlib import Path

from metagente_luna_s4.c05_validator import (
    _functional_population_passes,
    _validate_row,
    contradictions,
    validate,
)
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    independently_validate_case,
)
from metagente_luna_s4.reconcile import amendments, intersection, manifest


def _population(status: str, **extra) -> list[dict]:
    rows = []
    for number in range(1, 1001):
        row = {"CASE_ID": f"MGL5-INF-{number:04d}", "execution_status": status, "contract_status": status}
        row.update(extra)
        rows.append(row)
    return rows


def _write_artifact(root, relative, payload):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, (dict, list)):
        path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    else:
        path.write_text(payload, encoding="utf-8")
    return {"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _rewrite_run_artifact(run, root, name, payload):
    reference = run["artifacts"][name]
    path = root / reference["path"]
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    reference["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    sums_reference = run["artifacts"]["sha256sums"]
    sums_path = root / sums_reference["path"]
    sums_content = "".join(
        f"{artifact['sha256']}  {artifact['path']}\n"
        for artifact_name, artifact in sorted(run["artifacts"].items())
        if artifact_name != "sha256sums"
    )
    sums_path.write_text(sums_content, encoding="utf-8")
    sums_reference["sha256"] = hashlib.sha256(sums_path.read_bytes()).hexdigest()



def _source_reference(case_id):
    repository_root = Path(__file__).resolve().parents[4]
    source_file = "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt"
    source_bytes = (repository_root / source_file).read_bytes()
    lines = source_bytes.splitlines(keepends=True)
    start = next(index for index, line in enumerate(lines) if case_id.encode("utf-8") in line)
    end = min(start + 5, len(lines))
    excerpt = b"".join(lines[start:end])
    git_blob = hashlib.sha1(b"blob " + str(len(source_bytes)).encode("ascii") + b"\0" + source_bytes).hexdigest()
    excerpt_text = excerpt.decode("utf-8")
    metadata = {
        "source_file": source_file, "line_start": start + 1, "line_end": end,
        "file_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "excerpt_sha256": hashlib.sha256(excerpt).hexdigest(),
        "source_blob": git_blob,
    }
    prefixes = {
        "operation": "FUENTE/OPERACIÓN:",
        "acceptance_criterion": "PASS:",
        "oracle_requirement": "ORÁCULO:",
    }
    for field, prefix in prefixes.items():
        metadata[field] = next(
            line.split(":", 1)[1].strip()
            for line in excerpt_text.splitlines() if line.startswith(prefix)
        )
    return metadata, excerpt_text


def _valid_row_with_artifacts(tmp_path, case_id="MGL5-INF-0001"):
    repetitions = []
    controls = []
    run_specs = [
        ("NORMAL", {"sample": "normal"}, None),
        ("NORMAL", {"sample": "normal"}, None),
        ("NORMAL", {"sample": "normal"}, None),
        ("NEGATIVE", {"sample": "negative"}, {"definition": "negative input", "expected_behavior": "reject invalid input", "source": "test-spec"}),
        ("BOUNDARY", {"sample": "boundary"}, {"definition": "boundary input", "expected_behavior": "accept boundary", "source": "test-spec"}),
    ]
    for index, (kind, input_value, control) in enumerate(run_specs, start=1):
        run_id = f"run-{case_id[-4:]}-{index:04d}"
        oracle_source = _write_artifact(tmp_path, f"{run_id}/oracle_source.py", "def oracle(value): return value == 1")
        producer_source = _write_artifact(tmp_path, f"{run_id}/producer_source.py", "def producer(value): return value + 0")
        source_metadata, source_excerpt_text = _source_reference(case_id)
        source_excerpt = _write_artifact(tmp_path, f"{run_id}/source_excerpt.txt", source_excerpt_text)
        artifacts = {
            "fixture": _write_artifact(tmp_path, f"{run_id}/fixture.json", {
                "case_id": case_id, "run_id": run_id, "fixture_id": "fixture-v1",
                "run_kind": kind, "input": input_value, "control": control, "source": source_metadata,
            }),
            "environment": _write_artifact(tmp_path, f"{run_id}/environment.json", {
                "case_id": case_id, "run_id": run_id, "environment_id": "pytest-local",
                "isolation": {
                    "mode": "DOCKER_RESTRICTED_CONTAINER",
                    "process_isolated": True,
                    "containerized": True,
                    "network_disabled": True,
                    "root_filesystem_read_only": True,
                    "capabilities_dropped": True,
                    "non_root_uid": 65534,
                    "resource_limits": {"pids": 64, "memory": "256m", "cpus": 1},
                    "image_id": "sha256:" + "a" * 64,
                    "workspace_ephemeral": True,
                    "cwd_isolated": True,
                    "home_isolated": True,
                    "tmp_isolated": True,
                    "sandbox": False,
                    "container_restrictions_verified": True,
                    "kernel_isolation": "SHARED_HOST_KERNEL_NOT_VM",
                },
            }),
            "procedure": _write_artifact(tmp_path, f"{run_id}/procedure.json", {
                "case_id": case_id, "run_id": run_id, "steps": ["invoke", "observe"],
            }),
            "control_spec": _write_artifact(tmp_path, f"{run_id}/control_spec.json", {
                "case_id": case_id, "run_id": run_id, "run_kind": kind, "control": control,
            }),
            "stdout": _write_artifact(tmp_path, f"{run_id}/stdout.txt", "execution output"),
            "stderr": _write_artifact(tmp_path, f"{run_id}/stderr.txt", ""),
            "observed": _write_artifact(tmp_path, f"{run_id}/observed.json", {
                "case_id": case_id, "run_id": run_id, "value": "observed",
            }),
            "oracle": _write_artifact(tmp_path, f"{run_id}/oracle.json", {
                "case_id": case_id, "run_id": run_id, "independent": True,
                "producer_used_as_oracle": False, "oracle_module": "oracle_impl",
                "producer_module": "producer_impl", "oracle_source_sha256": oracle_source["sha256"],
                "producer_source_sha256": producer_source["sha256"], "result": "PASS",
            }),
            "oracle_source": oracle_source,
            "producer_source": producer_source,
            "source_excerpt": source_excerpt,
            "metrics": _write_artifact(tmp_path, f"{run_id}/metrics.json", {
                "case_id": case_id, "run_id": run_id, "duration_ms": 1,
            }),
        }
        artifacts["environment_lock"] = _write_artifact(
            tmp_path, f"{run_id}/environment.lock", "python==3.12\npytest==8.3.0\n"
        )
        sums_content = "".join(
            f"{entry['sha256']}  {entry['path']}\n"
            for _, entry in sorted(artifacts.items())
        )
        artifacts["sha256sums"] = _write_artifact(
            tmp_path, f"{run_id}/SHA256SUMS", sums_content
        )
        run = {
            "kind": kind, "run_id": run_id, "case_id": case_id,
            "clean_state": True, "execution_status": "PASS", "exit_code": 0,
            "agent_version": "test-agent-1", "executor_version": "test-executor-1",
            "machinery": "DOCKER_RESTRICTED_CONTAINER", "started": 1.0, "ended": 2.0,
            "artifacts": artifacts,
        }
        (repetitions if kind == "NORMAL" else controls).append(run)
    row = {
        "CASE_ID": case_id, "execution_status": "PASS", "contract_status": "NOT_A_PASS",
        "repetitions": repetitions, "controls": controls,
    }
    row["independent_validation"] = independently_validate_case(row, tmp_path)
    return row

def test_population_intersection_is_exact():
    report = intersection()
    assert report["helper_records"] == 106
    assert report["helper_criterion_met"] == 103
    assert report["helper_blocked"] == 3
    assert report["met_inside_m0_fail"] == 83
    assert report["met_inside_m0_pass"] == 20
    assert report["blocked_inside_m0_fail"] == 3
    assert report["m0_fail_without_helper"] == 894
    assert report["identity"] == "83 + 3 + 894 = 980"
    assert report["contractual_pass"] == 0


def test_withdrawn_claims_stay_out_of_contractual_pass():
    by_id = {row["CASE_ID"]: row for row in amendments()}
    assert len(by_id) == 106
    for case_id in ("MGL5-INF-0106", "MGL5-INF-0109", "MGL5-INF-0632"):
        assert by_id[case_id]["S4_HELPER_RESULT"] == "CRITERION_MET"
        assert by_id[case_id]["HELPER_DISPOSITION"] == "WITHDRAWN"
        assert by_id[case_id]["CONTRACTUAL_RESULT"] == "BLOCKED"
        assert by_id[case_id]["ROOT_CAUSE"]


def test_investigation_flag_cannot_turn_not_run_into_c05():
    rows = _population("NOT_RUN", individual_investigation=True)
    verdict = validate(rows)
    assert verdict["c05_passed"] is False
    assert verdict["c05_status"] == "NOT_PASSED"
    assert verdict["not_run"] == 1000
    assert verdict["authentic_results"] == 0
    assert verdict["not_run_counts_as_execution"] is False
    assert "investigation-is-not-execution" in verdict["rejected"][0]["reasons"]
    assert "evidence-root-not-supplied" in verdict["rejected"][0]["reasons"]
    assert len(verdict["rejected"]) == 1000


def test_inline_self_hashed_payload_is_not_execution_evidence():
    rows = _population("FAIL", evidence_payload="FAIL:1", evidence_sha256=hashlib.sha256(b"FAIL:1").hexdigest())
    verdict = validate(rows)
    assert verdict["c05_passed"] is False
    assert verdict["authentic_results"] == 0
    assert "evidence-root-not-supplied" in verdict["rejected"][0]["reasons"]


def test_real_persisted_artifacts_are_verified_for_a_dossier(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    assert _validate_row(row, tmp_path) == []


def test_primary_and_independent_validators_accept_exact_restricted_docker_profile(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)

    errors = _validate_row(row, tmp_path)
    independent = independently_validate_case(row, tmp_path)

    assert errors == []
    assert independent["status"] == "PASS"
    assert independent["checked_run_count"] == 5
    assert independent["checked_artifact_count"] == 70
    assert independent["findings"] == []
    for run in row["repetitions"] + row["controls"]:
        environment = json.loads((tmp_path / run["artifacts"]["environment"]["path"]).read_text())
        isolation = environment["isolation"]
        assert isolation["image_id"] == "sha256:" + "a" * 64
        assert isolation["kernel_isolation"] == "SHARED_HOST_KERNEL_NOT_VM"


def test_primary_and_independent_validators_reject_host_process_evidence(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    run = row["repetitions"][0]
    environment_reference = run["artifacts"]["environment"]
    environment_path = tmp_path / environment_reference["path"]
    environment = json.loads(environment_path.read_text(encoding="utf-8"))
    environment["isolation"] = {
        "mode": "FRESH_PROCESS_TEMPORARY_WORKSPACE",
        "process_isolated": True,
        "containerized": False,
        "network_disabled": False,
        "root_filesystem_read_only": False,
        "capabilities_dropped": False,
        "non_root_uid": None,
        "resource_limits": None,
        "image_id": None,
        "workspace_ephemeral": True,
        "cwd_isolated": True,
        "home_isolated": True,
        "tmp_isolated": True,
        "sandbox": False,
        "container_restrictions_verified": False,
        "kernel_isolation": "SHARED_HOST_KERNEL_NOT_VM",
    }
    _rewrite_run_artifact(run, tmp_path, "environment", environment)

    errors = _validate_row(row, tmp_path)
    independent = independently_validate_case(row, tmp_path)

    assert "clean-state-isolation-not-proven" in errors
    assert independent["status"] == "FAIL"
    assert "restricted-docker-profile-not-proven" in independent["findings"]


def test_primary_and_independent_validators_reject_each_incomplete_docker_profile_field(tmp_path):
    invalid_values = {
        "mode": "FRESH_PROCESS_TEMPORARY_WORKSPACE",
        "process_isolated": False,
        "containerized": False,
        "network_disabled": False,
        "root_filesystem_read_only": False,
        "capabilities_dropped": False,
        "non_root_uid": 0,
        "resource_limits": {"pids": 64, "memory": "512m", "cpus": 1},
        "image_id": "sha256:invalid",
        "workspace_ephemeral": False,
        "cwd_isolated": False,
        "home_isolated": False,
        "tmp_isolated": False,
        "sandbox": True,
        "container_restrictions_verified": False,
        "kernel_isolation": "VM",
    }

    for field, invalid_value in invalid_values.items():
        case_root = tmp_path / field
        row = _valid_row_with_artifacts(case_root)
        run = row["repetitions"][0]
        environment_reference = run["artifacts"]["environment"]
        environment_path = case_root / environment_reference["path"]
        environment = json.loads(environment_path.read_text(encoding="utf-8"))
        environment["isolation"][field] = invalid_value
        _rewrite_run_artifact(run, case_root, "environment", environment)

        independent = independently_validate_case(row, case_root)
        row["independent_validation"] = independent
        errors = _validate_row(row, case_root)

        assert independent["status"] == "FAIL", field
        assert "restricted-docker-profile-not-proven" in independent["findings"], field
        assert "clean-state-isolation-not-proven" in errors, field


def test_primary_and_independent_validators_reject_image_id_drift_within_five_runs(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    run = row["controls"][0]
    environment_reference = run["artifacts"]["environment"]
    environment_path = tmp_path / environment_reference["path"]
    environment = json.loads(environment_path.read_text(encoding="utf-8"))
    environment["isolation"]["image_id"] = "sha256:" + "b" * 64
    _rewrite_run_artifact(run, tmp_path, "environment", environment)

    errors = _validate_row(row, tmp_path)
    independent = independently_validate_case(row, tmp_path)

    assert "restricted-docker-image-not-consistent-across-five-runs" in errors
    assert independent["status"] == "FAIL"
    assert "restricted-docker-image-not-consistent-across-five-runs" in independent["findings"]


def test_population_gate_rejects_image_id_drift_between_dossiers(tmp_path):
    rows = _population("NOT_RUN")
    rows[0] = _valid_row_with_artifacts(tmp_path, "MGL5-INF-0001")
    rows[1] = _valid_row_with_artifacts(tmp_path, "MGL5-INF-0002")
    for run in rows[1]["repetitions"] + rows[1]["controls"]:
        reference = run["artifacts"]["environment"]
        path = tmp_path / reference["path"]
        environment = json.loads(path.read_text(encoding="utf-8"))
        environment["isolation"]["image_id"] = "sha256:" + "b" * 64
        _rewrite_run_artifact(run, tmp_path, "environment", environment)

    # The evidence mutation changes the per-case evidence digest. Recompute
    # the independent attestation so this adversarial test isolates the
    # population-wide image-pin invariant rather than testing a stale digest.
    rows[1]["independent_validation"] = independently_validate_case(rows[1], tmp_path)
    assert rows[0]["independent_validation"]["status"] == "PASS"
    assert rows[1]["independent_validation"]["status"] == "PASS"

    report = validate(rows, evidence_root=tmp_path)

    assert report["authentic_results"] == 2
    assert report["sandbox_image_id"] is None
    assert report["sandbox_image_ids"] == ["sha256:" + "a" * 64, "sha256:" + "b" * 64]
    assert report["evidence_consistency_problems"] == [
        "sandbox-image-not-uniform-across-executed-population"
    ]
    assert report["c05_passed"] is False


def test_caller_cannot_forge_independent_validation_pass(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    row["independent_validation"] = {
        "validator_id": "LUNA_C05_INDEPENDENT_VALIDATOR",
        "validator_version": "1.0.0",
        "status": "PASS",
        "case_id": row["CASE_ID"],
        "evidence_digest": "0" * 64,
        "checked_run_count": 5,
        "checked_artifact_count": 70,
        "method": "INDEPENDENT_RECOMPUTATION",
        "findings": [],
    }
    assert "independent-case-validation-missing-or-invalid" in _validate_row(row, tmp_path)


def test_artifact_tampering_is_detected(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    artifact = row["repetitions"][0]["artifacts"]["observed"]
    (tmp_path / artifact["path"]).write_text('{"tampered":true}', encoding="utf-8")
    errors = _validate_row(row, tmp_path)
    assert any("artifact-digest-mismatch" in error for error in errors)


def test_contract_status_cannot_contradict_execution():
    row = {"execution_status": "FAIL", "contract_status": "PASS"}
    assert "fail-promoted-to-contract-pass" in contradictions(row)
    assert "non-success-promoted-to-contract-pass" in contradictions(
        {"execution_status": "BLOCKED", "contract_status": "PASS"}
    )


def test_oracle_must_be_independent_and_bound_to_case_and_run(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    oracle = row["repetitions"][0]["artifacts"]["oracle"]
    payload = {"case_id": row["CASE_ID"], "run_id": row["repetitions"][0]["run_id"],
               "independent": False, "producer_used_as_oracle": True, "result": "PASS"}
    path = tmp_path / oracle["path"]
    path.write_text(json.dumps(payload), encoding="utf-8")
    oracle["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    errors = _validate_row(row, tmp_path)
    assert "oracle-not-independent" in errors
    assert "oracle-circular" in errors


def test_repetition_and_run_id_requirements_are_enforced(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    row["repetitions"][1]["run_id"] = row["repetitions"][0]["run_id"]
    errors = _validate_row(row, tmp_path)
    assert "duplicate-run-id-within-case" in errors


def test_missing_environment_and_clean_state_are_rejected(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    row["repetitions"][0]["clean_state"] = False
    row["repetitions"][0]["artifacts"].pop("environment")
    errors = _validate_row(row, tmp_path)
    assert "clean-state-not-proven" in errors
    assert "artifact-environment-missing" in errors


def test_cross_case_run_id_reuse_is_detected():
    rows = _population("NOT_RUN")
    rows[0] = {"CASE_ID": "MGL5-INF-0001", "execution_status": "FAIL",
               "contract_status": "FAIL", "repetitions": [{"run_id": "run-duplicate-0001"}]}
    rows[1] = {"CASE_ID": "MGL5-INF-0002", "execution_status": "FAIL",
               "contract_status": "FAIL", "repetitions": [{"run_id": "run-duplicate-0001"}]}
    verdict = validate(rows)
    assert any("run-id-reused-across-cases" in item["reasons"] for item in verdict["rejected"])


def test_population_and_historical_claims_remain_unaccredited():
    rows = _population("NOT_RUN")
    assert validate(rows)["c05_passed"] is False
    assert manifest()["c05_status"] == "NOT_PASSED"
    assert manifest()["global_condition_counter"] == "4/26"


def test_evidence_paths_cannot_be_reused_between_repetitions(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    first = row["repetitions"][0]["artifacts"]["fixture"]
    row["repetitions"][1]["artifacts"]["fixture"] = dict(first)
    rows = _population("NOT_RUN")
    rows[0] = row
    verdict = validate(rows, evidence_root=tmp_path)
    reasons = verdict["rejected"][0]["reasons"]
    assert any(reason.startswith("evidence-path-reused:") for reason in reasons)


def test_relabeling_same_input_as_negative_and_boundary_is_rejected(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    first = row["repetitions"][0]["artifacts"]["fixture"]
    second = row["controls"][0]["artifacts"]["fixture"]
    source = json.loads((tmp_path / first["path"]).read_text(encoding="utf-8"))
    target_path = tmp_path / second["path"]
    target = json.loads(target_path.read_text(encoding="utf-8"))
    target["input"] = source["input"]
    target_path.write_text(json.dumps(target, sort_keys=True), encoding="utf-8")
    second["sha256"] = hashlib.sha256(target_path.read_bytes()).hexdigest()
    errors = _validate_row(row, tmp_path)
    assert "negative-and-boundary-inputs-must-be-distinct" in errors

def test_complete_blocked_preflights_never_satisfy_functional_c05_gate():
    blocked = [
        {"CASE_ID": f"MGL5-INF-{number:04d}", "execution_status": "BLOCKED",
         "contract_status": "NOT_A_PASS"}
        for number in range(1, 1001)
    ]
    assert _functional_population_passes(blocked) is False


def test_functional_c05_gate_requires_all_1000_contractual_operation_passes():
    passed = [
        {"CASE_ID": f"MGL5-INF-{number:04d}", "execution_status": "PASS",
         "contract_status": "PASS"}
        for number in range(1, 1001)
    ]
    assert _functional_population_passes(passed) is True
    passed[-1]["execution_status"] = "BLOCKED"
    assert _functional_population_passes(passed) is False

def test_independent_arithmetic_controls_are_separate_and_fail_closed():
    assert _independent_control_accepts(
        "arithmetic-parse-rejected", {"rejected": True, "reason": "invalid expression", "expression": "2+*3"}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "arithmetic-parse-rejected", {"rejected": False, "value": 14, "expression": "2+3*4"}, "EXECUTED"
    ) is False
    assert _independent_control_accepts(
        "arithmetic-value:10", {"rejected": False, "value": 10, "expression": "2*3+4"}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "arithmetic-value:7", {"rejected": False, "value": 7, "expression": "1+2*3"}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "arithmetic-value:14", {"rejected": False, "value": 14, "expression": "2+3*4"}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "arithmetic-value:14", {"rejected": False, "value": 10, "expression": "2*3+4"}, "EXECUTED"
    ) is False


def test_independent_ieee_control_oracles_are_separate_and_fail_closed():
    assert _independent_control_accepts(
        "finite-not-nan", {"is_nan": False, "equals_itself": True, "ordinary": True, "serialization_rejected": False, "serialized": '{"value": 1.0}'}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "negative-nan-edge", {"is_nan": True, "equals_itself": False, "ordinary": False, "sign_negative": True, "serialization_rejected": True, "serialized": None}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "negative-nan-edge", {"is_nan": True, "equals_itself": False, "ordinary": False, "sign_negative": False, "serialization_rejected": True, "serialized": None}, "EXECUTED"
    ) is False
    assert _independent_control_accepts(
        "finite-not-infinite", {"positive_is_infinite": False, "negative_is_infinite": False, "output_format": "1.0 -1.0"}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "negative-infinity-edge", {"positive_sign": True, "negative_sign": True, "positive_is_infinite": False, "negative_is_infinite": True, "output_format": "0.0 -inf"}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "zero-not-subnormal", {"is_subnormal": False, "float32_bits_hex": "00000000", "float64_bits_hex": "0000000000000000", "precision_loss_on_widening": False}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "smallest-normal-edge", {"is_subnormal": False, "float32_bits_hex": "00800000", "float64_bits_hex": "3810000000000000", "precision_loss_on_widening": False}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "smallest-normal-edge", {"is_subnormal": False, "float32_bits_hex": "00800000", "float64_bits_hex": "3810000000000000", "precision_loss_on_widening": False}, "BLOCKED"
    ) is False


def test_independent_control_oracle_is_separate_and_fails_closed():
    assert _independent_control_accepts(
        "different-text", {"recovered": "Luna-2025"}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "different-text", {"recovered": "Luna-2026"}, "EXECUTED"
    ) is False
    assert _independent_control_accepts(
        "empty-roundtrip", {"bytes_hex": ""}, "BLOCKED"
    ) is False
    assert _independent_control_accepts(
        "unregistered-expectation", {"value": "anything"}, "EXECUTED"
    ) is False
    assert _independent_control_accepts(
        "empty-record-set", {"records": [], "rejected": False}, "EXECUTED"
    ) is True
    assert _independent_control_accepts(
        "single-underflow",
        {"underflow_count": 1, "events": [{"operation": "underflow", "source": "pop"}]},
        "EXECUTED",
    ) is True
    assert _independent_control_accepts(
        "empty-stack-sequence", {"events": [], "stack": [], "underflow_count": 0}, "EXECUTED"
    ) is True

def test_contractual_pass_requires_explicit_three_run_and_two_control_adjudication(tmp_path):
    row = _valid_row_with_artifacts(tmp_path)
    row["contract_status"] = "PASS"

    errors = _validate_row(row, tmp_path)

    assert "contract-adjudication-missing-or-failed" in errors
