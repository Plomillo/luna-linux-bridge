from __future__ import annotations

import json
import os
from pathlib import Path

from metagente_luna_s3.d05_oracle import os_probe_oracle
from metagente_luna_s3.registry import REGISTRY
from metagente_luna_s4.controls import _build, accepts
from metagente_luna_s4.d05_batch import CASES as D05_CASES
from metagente_luna_s4.independent_validator import (
    _independent_control_accepts,
    _outside_runner_namespace_matches_0239,
    independently_validate_case,
)


def _base_observation(variant: str) -> dict:
    mount = os.readlink("/proc/self/ns/mnt")
    network = os.readlink("/proc/self/ns/net")
    return {
        "case_id": "MGL5-INF-0239",
        "variant": variant,
        "mount_namespace": "mnt:[4026539999]",
        "host_mount_namespace": mount,
        "network_namespace": "net:[4026539998]",
        "host_network_namespace": network,
        "mount_namespace_ref_valid": True,
        "network_namespace_ref_valid": True,
        "namespace_references_valid": True,
        "mount_namespace_separated": True,
        "network_namespace_separated": True,
        "root_read_only": True,
        "source_bind_read_only": True,
        "tmpfs_policy_verified": True,
        "hook_tmpfs_policy_verified": True,
        "filesystem_restrictions_verified": True,
        "network_interfaces": ["lo"],
        "ipv4_external_default_routes": [],
        "ipv6_external_default_routes": [],
        "loopback_only": True,
        "network_routes_absent": True,
        "network_restrictions_verified": True,
        "uid": 65534,
        "euid": 65534,
        "effective_capabilities": 0,
        "no_new_privileges": True,
        "process_restrictions_verified": True,
        "external_network_used": False,
        "rejected": False,
    }


def test_0239_is_a_typed_source_capability_with_both_controls():
    _build()
    specs = [item for item in D05_CASES if item.get("case_id") == "MGL5-INF-0239"]
    assert len(specs) == 1
    assert specs[0]["capability_id"] == "d05_os_probe"
    assert "d05_os_probe" in REGISTRY
    assert accepts(
        "d05-0239-negative",
        {
            "case_id": "MGL5-INF-0239",
            "variant": "negative",
            "invalid_host_namespace_rejected": True,
            "rejected": True,
            "reason": "invalid_host_namespace_reference",
            "external_network_used": False,
        },
        "FAIL",
    ) is True


def test_0239_normal_oracle_checks_inside_policy_and_runner_injected_outer_ids(monkeypatch):
    mount = os.readlink("/proc/self/ns/mnt")
    network = os.readlink("/proc/self/ns/net")
    monkeypatch.setenv("MGL5_HOST_MNT_NS", mount)
    monkeypatch.setenv("MGL5_HOST_NET_NS", network)
    observed = _base_observation("normal")
    arguments = {
        "case_id": "MGL5-INF-0239",
        "variant": "normal",
        "fixture": {"seed": 239},
    }
    verdict = os_probe_oracle(arguments, observed)
    assert verdict["ok"] is True
    attestation = {
        "runner_pid": os.getpid(),
        "mount_namespace_before": mount,
        "mount_namespace_after": mount,
        "network_namespace_before": network,
        "network_namespace_after": network,
    }
    assert _outside_runner_namespace_matches_0239(observed, attestation) is True
    tampered = dict(observed, host_mount_namespace="mnt:[123]")
    assert _outside_runner_namespace_matches_0239(tampered, attestation) is False
    changed_runner = dict(attestation, network_namespace_after="net:[123]")
    assert _outside_runner_namespace_matches_0239(observed, changed_runner) is False
    monkeypatch.setenv("MGL5_HOST_NET_NS", "net:[123]")
    assert os_probe_oracle(arguments, observed)["ok"] is False


def test_0239_negative_control_is_independently_rejected():
    observed = _base_observation("negative")
    observed.update({
        "rejected": True,
        "invalid_host_namespace_rejected": True,
        "reason": "invalid_host_namespace_reference",
    })
    assert accepts("d05-0239-negative", observed, "FAIL") is True
    assert _independent_control_accepts("d05-0239-negative", observed, "FAIL") is True


def test_0239_boundary_control_is_checked_against_outside_runner_namespace():
    observed = _base_observation("boundary")
    observed.update({
        "empty_tmp_fixture_created": True,
        "empty_tmp_fixture_removed": True,
    })
    assert accepts("d05-0239-boundary", observed, "EXECUTED") is True
    mount = os.readlink("/proc/self/ns/mnt")
    network = os.readlink("/proc/self/ns/net")
    attestation = {
        "runner_pid": os.getpid(),
        "mount_namespace_before": mount,
        "mount_namespace_after": mount,
        "network_namespace_before": network,
        "network_namespace_after": network,
    }
    assert _independent_control_accepts("d05-0239-boundary", observed, "EXECUTED", attestation) is True
    tampered = dict(observed, host_network_namespace="net:[123]")
    assert _independent_control_accepts("d05-0239-boundary", tampered, "EXECUTED", attestation) is False
    changed_runner = dict(attestation, mount_namespace_after="mnt:[123]")
    assert _independent_control_accepts("d05-0239-boundary", observed, "EXECUTED", changed_runner) is False


def test_0239_independent_validator_recomputes_preserved_attempt_2_evidence():
    repository_root = Path(__file__).resolve().parents[4]
    attempt = (
        repository_root
        / "missions/training-alta-resolucion-20261123/s3/reports/"
        / "C05_INDIVIDUAL_RESULT_MGL5-INF-0239_RUN_51313637671"
    )
    row = json.loads((attempt / "ledger.json").read_text(encoding="utf-8"))
    result = independently_validate_case(row, attempt / "evidence")
    assert result["status"] == "PASS", result
    assert result["checked_run_count"] == 5
    assert result["checked_artifact_count"] == 70
    assert result["findings"] == []
