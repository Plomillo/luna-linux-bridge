#!/usr/bin/env python3
"""M05 rootfs/initramfs construction followed by an actual QEMU kernel boot."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from runtime.orchestrator import run_product_pipeline
from runtime.uf_factory import manufacture_family_template


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _make_readable(root: Path, temporary_root: Path) -> None:
    temporary_root.chmod(0o755)
    for current, directories, files in os.walk(root, followlinks=False):
        directory = Path(current)
        if directory.is_symlink():
            raise RuntimeError("M05 workspace contains a symlink")
        directory.chmod(0o755)
        for name in directories:
            child = directory / name
            if child.is_symlink():
                raise RuntimeError("M05 workspace contains a symlink directory")
            child.chmod(0o755)
        for name in files:
            child = directory / name
            if child.is_symlink() or not child.is_file():
                raise RuntimeError("M05 workspace contains a non-regular file")
            child.chmod(0o644)


def run(evidence_out: Path) -> dict[str, Any]:
    busybox_source = Path(shutil.which("busybox") or "/bin/busybox")
    if not busybox_source.is_file():
        raise RuntimeError("busybox-static is required for the M05 rootfs boot witness")
    configured_kernel = os.environ.get("UF_M05_KERNEL_PATH")
    if configured_kernel:
        kernel = Path(configured_kernel)
    else:
        kernels = sorted(Path("/boot").glob("vmlinuz-*"))
        if not kernels:
            raise RuntimeError("no installed Linux kernel image found under /boot")
        kernel = kernels[-1]
    if not kernel.is_file() or not os.access(kernel, os.R_OK):
        raise RuntimeError("M05 kernel image is missing or unreadable")
    qemu = shutil.which("qemu-system-x86_64")
    if not qemu:
        raise RuntimeError("qemu-system-x86_64 is required for a real M05 boot test")

    mission = {
        "mission_id": "UF-PROJ-9903",
        "title": "M05 Linux kernel and rootfs boot acceptance",
        "objective": "Build a deterministic newc initramfs, validate its runtime dependencies and boot it with a Linux kernel under QEMU",
        "operation": "manufacture",
        "product_families": ["F01"],
        "knowledge_domains": ["D01"],
        "acceptance_criteria": [
            "newc initramfs and manifest are generated with verified hashes",
            "executable /init interpreter and ELF dependencies are present",
            "Linux kernel boots the generated initramfs",
            "PID 1 emits UF_M05_BOOT_OK and powers off",
        ],
        "constraints": [
            "No network access in the guest",
            "No writable host workspace mount in the guest",
            "No KVM acceleration; use bounded TCG execution",
        ],
    }
    mission_id = mission["mission_id"]
    authorization = {
        "approved": True,
        "mission_id": mission_id,
        "operation": "BUILD_INITRAMFS",
        "engine_ids": ["M05", "M16"],
        "authorization_id": "UF-M05-CI-BOOT-AUTH-001",
    }

    with tempfile.TemporaryDirectory(prefix="uf-live-m05-") as temp:
        temporary_root = Path(temp)
        workspace = manufacture_family_template(mission, temporary_root / "workspaces")
        _make_readable(workspace, temporary_root)
        rootfs = temporary_root / "rootfs"
        (rootfs / "bin").mkdir(parents=True)
        shutil.copyfile(busybox_source, rootfs / "bin" / "busybox")
        shutil.copyfile(busybox_source, rootfs / "bin" / "sh")
        (rootfs / "bin" / "busybox").chmod(0o755)
        (rootfs / "bin" / "sh").chmod(0o755)
        init_script = b"#!/bin/sh\necho UF_M05_BOOT_OK\n/bin/busybox poweroff -f\n"
        (rootfs / "init").write_bytes(init_script)
        (rootfs / "init").chmod(0o755)

        pipeline = run_product_pipeline(
            workspace, "BUILD_INITRAMFS", authorization,
            input_path=rootfs, timeout_seconds=90,
        )
        if pipeline.get("result") != "PASS":
            raise RuntimeError("F01 initramfs build and independent workspace validation failed")
        functional_path = workspace / "evidence" / "os-initramfs-receipt.json"
        independent_path = workspace / "evidence" / "independent-validation-report.json"
        integrity_path = workspace / "evidence" / "workspace-validation.json"
        functional = json.loads(functional_path.read_text(encoding="utf-8"))
        independent = json.loads(independent_path.read_text(encoding="utf-8"))
        integrity = json.loads(integrity_path.read_text(encoding="utf-8"))
        if functional.get("result") != "PASS" or independent.get("result") != "PASS" or integrity.get("result") != "PASS":
            raise RuntimeError("M05 functional build, independent readback or workspace integrity failed")

        initramfs = workspace / "artifacts" / "os" / "initramfs.cpio"
        if not initramfs.is_file() or initramfs.is_symlink():
            raise RuntimeError("M05 initramfs artifact is missing or unsafe")
        kernel_sha = _sha256(kernel)
        initramfs_sha = _sha256(initramfs)
        qemu_version = subprocess.run([qemu, "--version"], capture_output=True, text=True, timeout=10, check=True).stdout.splitlines()[0]
        command = [
            qemu, "-machine", "accel=tcg", "-cpu", "max", "-m", "256M", "-smp", "1",
            "-kernel", str(kernel), "-initrd", str(initramfs),
            "-append", "console=ttyS0 rdinit=/init panic=-1",
            "-nographic", "-monitor", "none", "-no-reboot",
        ]
        try:
            boot = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
        except subprocess.TimeoutExpired as exc:
            output = (exc.stdout or b"").decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            raise RuntimeError("M05 QEMU boot timed out: " + output[-4000:]) from exc
        boot_output = (boot.stdout or "") + "\n" + (boot.stderr or "")
        if boot.returncode != 0 or "UF_M05_BOOT_OK" not in boot_output:
            raise RuntimeError(
                f"M05 QEMU boot failed (exit={boot.returncode}); output tail: {boot_output[-6000:]}"
            )
        report = {
            "schema_version": "1.0",
            "evidence_type": "UF-M05-KERNEL-ROOTFS-BOOT-ACCEPTANCE-V1",
            "mission_id": mission_id,
            "source_commit": os.environ.get("GITHUB_SHA"),
            "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
            "workflow_run_number": os.environ.get("GITHUB_RUN_NUMBER"),
            "acceptance_status": "PASS",
            "kernel": {"path": kernel.name, "sha256": kernel_sha, "size_bytes": kernel.stat().st_size},
            "initramfs": {"path": "artifacts/os/initramfs.cpio", "sha256": initramfs_sha, "size_bytes": initramfs.stat().st_size},
            "busybox": {"path": str(busybox_source), "sha256": _sha256(busybox_source), "size_bytes": busybox_source.stat().st_size},
            "qemu": {"version": qemu_version, "machine": "x86_64 TCG", "cpu_model": "max", "memory": "256M", "vcpus": 1},
            "boot_test": {
                "result": "PASS",
                "exit_code": boot.returncode,
                "marker": "UF_M05_BOOT_OK",
                "marker_observed": True,
                "stdout_sha256": hashlib.sha256((boot.stdout or "").encode()).hexdigest(),
                "stderr_sha256": hashlib.sha256((boot.stderr or "").encode()).hexdigest(),
            },
            "functional_receipt_sha256": functional["receipt_sha256"],
            "independent_validation": {
                "result": independent["result"],
                "report_sha256": independent["report_sha256"],
                "validator": independent["validator"],
                "checked_output_count": independent["checked_output_count"],
            },
            "workspace_integrity": {
                "result": integrity["result"],
                "checked_artifact_count": len(integrity["checked_artifacts"]),
            },
            "orchestrator_receipt_sha256": pipeline["receipt_sha256"],
            "certification_status": "NOT_CERTIFIED",
            "limitations": [
                "This proves one x86_64 TCG boot of the generated initramfs, not a complete distro/kernel build matrix.",
                "Kernel and BusyBox binaries are supplied by the CI host package repositories and are identified by SHA-256.",
                "This does not prove hardware boot, firmware compatibility, or independent organizational certification.",
            ],
        }

    encoded = json.dumps(report, sort_keys=True, indent=2) + "\n"
    evidence_out.parent.mkdir(parents=True, exist_ok=True)
    evidence_out.write_text(encoded, encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.evidence_out)
    print(json.dumps({
        "acceptance_status": report["acceptance_status"],
        "kernel_sha256": report["kernel"]["sha256"],
        "initramfs_sha256": report["initramfs"]["sha256"],
        "boot_test": report["boot_test"]["result"],
        "marker_observed": report["boot_test"]["marker_observed"],
        "independent_validation": report["independent_validation"]["result"],
        "certification_status": report["certification_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
