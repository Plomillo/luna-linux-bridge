from __future__ import annotations

from metagente_luna_s4 import controls
from metagente_luna_s4.d05_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_d05_operating_system_cases_have_three_identical_normal_runs_and_independent_oracles():
    assert len(CASES) == 46
    for spec in CASES:
        case_id = spec["case_id"]
        if case_id == "MGL5-INF-0239":
            import os
            if not os.environ.get("MGL5_HOST_MNT_NS") or not os.environ.get("MGL5_HOST_NET_NS"):
                continue
        if case_id == "MGL5-INF-0218":
            from metagente_luna_s3.d05_exec import _readonly_mount_target

            if _readonly_mount_target() is None:
                continue
        if case_id == "MGL5-INF-0220":
            import os
            if not os.environ.get("MGL5_HOST_MNT_NS"):
                continue
        runs = [
            execute(
                spec["capability_id"], spec["arguments"], case_id,
            )
            for _ in range(3)
        ]
        assert all(row["execution_status"] == "EXECUTED" for row in runs), (
            spec["case_id"],
            [(row["execution_status"], row.get("stderr")) for row in runs],
        )
        assert runs[0]["observed"] == runs[1]["observed"] == runs[2]["observed"]
        assert all(row["oracle_result"]["ok"] is True for row in runs), (
            spec["case_id"],
            [row["oracle_result"] for row in runs],
        )


def test_d05_negative_and_boundary_controls_are_independently_adjudicated():
    controls._build()
    for spec in CASES:
        case_id = spec["case_id"]
        for kind in ("negative", "boundary"):
            if case_id == "MGL5-INF-0239":
                import os
                if not os.environ.get("MGL5_HOST_MNT_NS") or not os.environ.get("MGL5_HOST_NET_NS"):
                    continue
            if case_id == "MGL5-INF-0218":
                from metagente_luna_s3.d05_exec import _readonly_mount_target

                if _readonly_mount_target() is None:
                    continue
            item = controls.CONTROLS[case_id][kind]
            result = execute(
                item["capability_id"],
                item["arguments"],
                case_id,
                run_kind=kind.upper(),
                control_metadata={
                    "definition": f"{kind} D05 source control",
                    "expected_behavior": item["expect"],
                    "source": f"d05_batch.py:{case_id}:{kind}",
                },
            )
            assert result["execution_status"] in {"EXECUTED", "FAIL"}, (
                case_id,
                kind,
                result.get("stderr"),
            )
            assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), (
                case_id,
                kind,
                result,
            )
            assert _independent_control_accepts(
                item["expect"], result["observed"], result["lifecycle_status"]
            ), (case_id, kind, result)


def test_d05_registry_separates_producer_and_oracle_modules():
    from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY

    capability = "d05_os_probe"
    assert capability in REGISTRY
    assert capability in EXECUTORS
    assert capability in ORACLES
    assert EXECUTORS[capability].__module__ != ORACLES[capability].__module__

def test_d05_path_resolution_uses_resolved_absolute_executable(monkeypatch):
    import os
    import subprocess

    from metagente_luna_s3 import d05_exec

    real_run = subprocess.run
    invoked = []

    def tracked_run(command, **kwargs):
        invoked.append(command)
        # The restricted Docker worker mounts /tmp noexec. The fixture is
        # intentionally launched through the fixed shell, not directly.
        assert command[0] == "/bin/sh"
        assert os.path.isabs(command[1])
        return real_run(command, **kwargs)

    monkeypatch.setattr(d05_exec.subprocess, "run", tracked_run)
    expected = {"normal": "first", "negative": "second", "boundary": "first"}
    for variant, selected in expected.items():
        observed = d05_exec.os_probe(
            "MGL5-INF-0234",
            variant,
            {"path_order": [selected, "other"], "seed": 234},
        )
        assert observed["completed"] is True, (variant, observed)
        assert observed["selected"] == selected, (variant, observed)
        assert observed["absolute_path_verified"] is True, (variant, observed)
        assert observed["selected_executable"] == "mgl5-path-probe"
    assert len(invoked) == 3

def test_d05_path_resolution_does_not_discard_executable_on_noexec_mount(monkeypatch):
    import os

    from metagente_luna_s3 import d05_exec

    real_access = os.access

    def noexec_access(path, mode, *args, **kwargs):
        if mode & os.X_OK:
            return False
        return real_access(path, mode, *args, **kwargs)

    monkeypatch.setattr(d05_exec.os, "access", noexec_access)
    observed = d05_exec._path_probe("normal")
    # _path_probe creates its own fixture. The explicit access override models
    # noexec semantics while preserving regular-file metadata.
    assert observed["completed"] is True
    assert observed["selected"] == "first"
    assert observed["absolute_path_verified"] is True
def test_d05_memory_limit_plan_is_child_scoped_and_classifies_oom():
    spec = next(item for item in CASES if item["case_id"] == "MGL5-INF-0222")
    assert spec["arguments"]["fixture"] == {
        "seed": 222,
        "memory_limit_bytes": 67108864,
        "allocation_bytes": 268435456,
    }
    row = execute(spec["capability_id"], spec["arguments"], spec["case_id"])
    assert row["execution_status"] == "EXECUTED"
    assert row["observed"]["process_spawned"] is True
    assert row["observed"]["limit_detected"] is True
    assert row["observed"]["event"] == "MEMORY_LIMIT_EXHAUSTED"
    assert row["observed"]["ordinary_crash"] is False
    assert row["oracle_result"]["ok"] is True


def test_d05_systemd_state_fixture_distinguishes_all_four_states():
    from metagente_luna_s3.d05_exec import os_probe
    from metagente_luna_s3.d05_oracle import os_probe_oracle

    expected = {
        "active": ("loaded", "active", "running"),
        "inactive": ("loaded", "inactive", "dead"),
        "failed": ("loaded", "failed", "failed"),
        "not-found": ("not-found", "inactive", "dead"),
    }
    for state, (load, active, sub) in expected.items():
        args = {"case_id": "MGL5-INF-0227", "variant": "normal",
                "fixture": {"unit": "mgl5-inf-0227-demo.service", "state": state, "seed": 227}}
        observed = os_probe(**args)
        assert (observed["load_state"], observed["active_state"], observed["sub_state"]) == (load, active, sub)
        assert observed["detected_state"] == state
        assert os_probe_oracle(args, observed)["ok"] is True

    invalid = {"case_id": "MGL5-INF-0227", "variant": "negative",
               "fixture": {"unit": "mgl5-inf-0227-demo.service", "state": "active", "seed": 227}}
    rejected = os_probe(**invalid)
    assert rejected["rejected"] is True and rejected["queried"] is False
    assert os_probe_oracle(invalid, rejected)["ok"] is False
    assert controls.accepts("d05-0227-invalid-state-request-rejected", rejected, "EXECUTED")
    assert _independent_control_accepts("d05-0227-invalid-state-request-rejected", rejected, "EXECUTED")


def test_d05_environment_variable_is_child_scoped_and_secret_free():
    from metagente_luna_s3.d05_exec import os_probe
    from metagente_luna_s3.d05_oracle import os_probe_oracle

    variants = {"normal": "123", "negative": None, "boundary": ""}
    for variant, expected in variants.items():
        arguments = {"case_id": "MGL5-INF-0233", "variant": variant,
                     "fixture": {"seed": 233, "key": "test", "value": expected}}
        observed = os_probe(**arguments)
        assert observed["completed"] is True
        assert observed["value"] == expected
        assert observed["secret_leaked"] is False
        oracle = os_probe_oracle(arguments, observed)
        assert oracle["ok"] is (variant != "negative")
        if variant != "normal":
            expectation = f"d05-0233-{variant}"
            assert controls.accepts(expectation, observed, "EXECUTED")
            assert _independent_control_accepts(expectation, observed, "EXECUTED")


def test_mount_namespace_probe_compares_host_and_worker_namespace_identities():
    import os

    from metagente_luna_s3.d05_exec import os_probe
    from metagente_luna_s3.d05_oracle import os_probe_oracle
    current = os.readlink("/proc/self/ns/mnt")
    distinct_host = "mnt:[1]" if current != "mnt:[1]" else "mnt:[2]"
    normal_args = {"case_id": "MGL5-INF-0220", "variant": "normal",
                   "fixture": {"seed": 220, "host_namespace_override": distinct_host}}
    normal = os_probe(**normal_args)
    verdict = os_probe_oracle(normal_args, normal)
    assert normal["case_id"] == "MGL5-INF-0220"
    assert normal["namespace_diff_verified"] is True
    assert normal["host_namespace"] == distinct_host
    assert verdict["ok"] is True
    negative_args = {"case_id": "MGL5-INF-0220", "variant": "negative",
                     "fixture": {"seed": 220, "host_namespace_override": "invalid"}}
    negative = os_probe(**negative_args)
    from metagente_luna_s4.controls import accepts
    assert accepts("d05-0220-negative", negative, "FAIL") is True
    boundary_args = {"case_id": "MGL5-INF-0220", "variant": "boundary",
                     "fixture": {"seed": 220, "host_namespace_override": current}}
    boundary = os_probe(**boundary_args)
    assert os_probe_oracle(boundary_args, boundary)["ok"] is True


def test_d05_eight_remainder_cases_are_present_and_0239_is_source_backed():
    ids = {item["case_id"] for item in CASES}
    assert len(CASES) == 46
    for number in (210, 224, 225, 232, 240, 241, 242, 245):
        assert f"MGL5-INF-{number:04d}" in ids
    assert "MGL5-INF-0239" in ids
