from __future__ import annotations

import os

import pytest

from metagente_luna_s3.d05_exec import os_probe
from metagente_luna_s3.d05_oracle import _parse_dpkg_status_inventory, os_probe_oracle
from metagente_luna_s4.controls import accepts
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.isolation import isolation_evidence_valid
from metagente_luna_s4.runner import execute_isolated


def test_repair_profile_is_explicit_and_cannot_be_combined_with_docker(tmp_path):
    with pytest.raises(ValueError, match="unknown repair_profile"):
        execute_isolated(
            "d05_os_probe", {}, "MGL5-INF-0218", evidence_root=str(tmp_path),
            repair_profile="NOT_A_PROFILE",
        )
    with pytest.raises(ValueError, match="only valid for local execution"):
        execute_isolated(
            "d05_os_probe", {}, "MGL5-INF-0218", evidence_root=str(tmp_path),
            sandbox_image="sha256:" + "a" * 64,
            repair_profile="LOCAL_NAMESPACED_READONLY_V1",
        )


def test_dpkg_inventory_parser_preserves_multiarch_records():
    status = """Package: libc6
Status: install ok installed
Architecture: amd64
Version: 2.41-12+deb13u6
Description: GNU C Library
 continuation line

Package: libc6
Status: install ok installed
Architecture: i386
Version: 2.41-12+deb13u6

Package: base-files
Status: install ok installed
Architecture: amd64
Version: 13.8+deb13u8

Package: libc6
Status: deinstall ok config-files
Architecture: arm64
Version: old
"""
    records, names = _parse_dpkg_status_inventory(status)
    assert names == {"libc6", "base-files"}
    assert records == [
        {"name": "base-files", "version": "13.8+deb13u8", "architecture": "amd64"},
        {"name": "libc6", "version": "2.41-12+deb13u6", "architecture": "amd64"},
        {"name": "libc6", "version": "2.41-12+deb13u6", "architecture": "i386"},
    ]


def test_multiarch_boundary_observation_is_accepted_by_both_adjudicators():
    observed = {
        "case_id": "MGL5-INF-0248",
        "variant": "boundary",
        "rejected": False,
        "tool_available": True,
        "package_manager": "dpkg",
        "missing_packages": [],
        "exit_code": 0,
        "records": [
            {"name": "libc6", "version": "2.41-12+deb13u6", "architecture": "amd64"},
            {"name": "libc6", "version": "2.41-12+deb13u6", "architecture": "i386"},
        ],
    }
    assert accepts("d05-0248-boundary", observed, "EXECUTED") is True
    assert _independent_control_accepts("d05-0248-boundary", observed, "EXECUTED") is True


def test_namespaced_local_profile_describes_actual_execution_source(monkeypatch):
    current = os.readlink("/proc/self/ns/mnt")
    host = "mnt:[0]" if current != "mnt:[0]" else "mnt:[1]"
    monkeypatch.setenv("MGL5_LOCAL_NAMESPACED_PROFILE", "LOCAL_NAMESPACED_READONLY_V1")
    arguments = {
        "case_id": "MGL5-INF-0220",
        "variant": "normal",
        "fixture": {"seed": 220, "host_namespace_override": host},
    }
    observed = os_probe(**arguments)
    assert observed["execution_profile"] == "LOCAL_NAMESPACED_READONLY_V1"
    assert observed["proc_readable"] is True
    assert observed["namespace_diff_verified"] is True
    assert observed["mount_namespace_verified"] is True
    assert observed["container_mount_namespace_verified"] is False
    assert observed["comparison_source"] == "host-runner-namespace-injected-before-namespaced-local-worker"
    assert os_probe_oracle(arguments, observed)["ok"] is True


def test_isolation_validation_requires_complete_repair_profile_metadata():
    base = {
        "mode": "FRESH_PROCESS_TEMPORARY_WORKSPACE",
        "process_isolated": True,
        "workspace_ephemeral": True,
        "cwd_isolated": True,
        "home_isolated": True,
        "tmp_isolated": True,
        "sandbox": False,
        "kernel_isolation": "SHARED_HOST_KERNEL_NOT_VM",
        "containerized": False,
        "network_disabled": False,
        "root_filesystem_read_only": False,
        "capabilities_dropped": False,
        "container_restrictions_verified": False,
        "image_id": None,
    }
    assert isolation_evidence_valid(base) is True
    repair = dict(base, **{
        "repair_profile": "LOCAL_NAMESPACED_READONLY_V1",
        "repair_source_version": "s3-repair-v1",
        "path_sbin_dirs_appended": ["/usr/sbin", "/sbin"],
        "worker_path": "/usr/bin:/bin:/usr/sbin:/sbin",
        "worker_user_mount_namespace": True,
        "ephemeral_readonly_bind_mount": True,
        "readonly_bind_source_in_ephemeral_workspace": True,
        "host_mount_namespace_injected": True,
    })
    assert isolation_evidence_valid(repair) is True
    broken = dict(repair)
    broken["worker_user_mount_namespace"] = False
    assert isolation_evidence_valid(broken) is False
    unknown = dict(repair)
    unknown["repair_profile"] = "UNRECORDED"
    assert isolation_evidence_valid(unknown) is False
