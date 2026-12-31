import pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from release_validator import IndependentReleaseValidator, detect_qemu_accelerator
def test_c26_requires_two_independent_native_wayland_clean_installations(tmp_path):
 for n in ("deb","sh","manifest"): (tmp_path/n).write_text(n)
 v=IndependentReleaseValidator(deb_path=tmp_path/"deb",shell_path=tmp_path/"sh",manifest_path=tmp_path/"manifest")
 missing=v.validate_report({})
 assert missing["status"]=="BLOCKED"
 report={"clean_vm_installations":{k:{"state":"PASS","target_os":"Debian GNU/Linux 13","desktop":"KDE Plasma","display_protocol":"Wayland","native_wayland":True} for k in ("deb","shell")},
   "functional_parity":True,"independent_environments":True,
   "virtualization":{"accelerator":"tcg","accelerator_used":"tcg","qemu_instance_accelerators":["tcg"],"x11_substitution_used":False}}
 assert v.validate_report(report)["status"]=="PASS"
 report["clean_vm_installations"]["shell"]["display_protocol"]="X11"
 assert v.validate_report(report)["status"]=="BLOCKED"
def test_c26_no_qemu_media_means_no_installs(tmp_path):
 for n in ("deb","sh","manifest"): (tmp_path/n).write_text(n)
 v=IndependentReleaseValidator(deb_path=tmp_path/"deb",shell_path=tmp_path/"sh",manifest_path=tmp_path/"manifest")
 vm=v.inspect_virtualization()
 assert vm["clean_vm_installations"]["deb"]["state"]=="NOT_RUN" and vm["native_wayland_verified"] is False


def test_c26_v12_supervisor_accepts_only_consistent_exit_and_report():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_execution_contract import validate_c26_executor_completion

    binding = ("task-1", "plan-1", "a" * 64,
               "work/c05-v4-d15-control-repair-20261202", "b" * 40)
    blocked = {"condition_id":"C26","task_id":"task-1","plan_id":"plan-1",
               "plan_sha256":"a"*64,"branch":binding[3],"source_commit":binding[4],
               "status":"BLOCKED"}
    passed = dict(blocked, status="PASS")
    assert validate_c26_executor_completion(1, blocked, *binding) == "BLOCKED"
    assert validate_c26_executor_completion(0, passed, *binding) == "PASS"


def test_c26_v12_supervisor_rejects_zero_exit_with_blocked_report():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_execution_contract import validate_c26_executor_completion
    report={"condition_id":"C26","task_id":"task-1","plan_id":"plan-1",
        "plan_sha256":"a"*64,"branch":"work/c05-v4-d15-control-repair-20261202",
        "source_commit":"b"*40,"status":"BLOCKED"}
    with pytest.raises(RuntimeError, match="ZERO_EXIT_WITH_NONPASS_REPORT"):
        validate_c26_executor_completion(0,report,"task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)


def test_c26_v12_supervisor_rejects_nonzero_exit_without_blocked_report():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_execution_contract import validate_c26_executor_completion
    report={"condition_id":"C26","task_id":"task-1","plan_id":"plan-1",
        "plan_sha256":"a"*64,"branch":"work/c05-v4-d15-control-repair-20261202",
        "source_commit":"b"*40,"status":"PASS"}
    with pytest.raises(RuntimeError, match="NONZERO_EXIT_WITHOUT_BLOCKED_REPORT"):
        validate_c26_executor_completion(1,report,"task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)


def test_c26_v12_supervisor_rejects_report_plan_binding_mismatch():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custosz12"))
    from c26_execution_contract import validate_c26_executor_completion
    report={"condition_id":"C26","task_id":"other-task","plan_id":"plan-1",
        "plan_sha256":"a"*64,"branch":"work/c05-v4-d15-control-repair-20261202",
        "source_commit":"b"*40,"status":"BLOCKED"}
    with pytest.raises(RuntimeError, match="REPORT_BINDING_MISMATCH"):
        validate_c26_executor_completion(1,report,"task-1","plan-1","a"*64,
            "work/c05-v4-d15-control-repair-20261202","b"*40)


def test_c26_install_clone_receives_exact_source_commit_binding():
    import pathlib
    s3 = pathlib.Path(__file__).resolve().parents[1]
    source = (s3 / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    assert "def install_on_clone(base,method,expected_head):" in source
    assert 'deb=install_on_clone(base,"deb",head)' in source
    assert 'shell=install_on_clone(base,"shell",head)' in source
    assert 'if source_commit!=expected_head:' in source


def _lifecycle_fixture(method="deb"):
    smoke = {
        "runtime_entrypoint_self_test_pass": True,
        "source_revision_recheck_pass": True,
        "piper_cli_pass": True,
        "whisper_cli_pass": True,
        "voice_e2e_pass": True,
        "gui_launcher_pass": True,
        "gui_wayland_runtime_launch_pass": True,
        "systemd_unit_load_pass": True,
        "kitty_package_pass": True,
        "kitty_session_tabs": 5,
        "kitty_observer_read_only_pass": True,
        "kitty_wayland_session_launch_pass": True,
        "self_test_output_sha256": "a" * 64,
        "source_revision_check_log_sha256": "b" * 64,
    }
    lifecycle = {
        "initial_runtime_self_test": dict(smoke, phase="initial"),
        "update_reinstall_runtime_self_test": dict(smoke, phase="after-update-reinstall"),
        "final_runtime_self_test": dict(smoke, phase="final-reinstall"),
        "update_pass": True,
        "reinstall_pass": True,
        "uninstall_pass": True,
        "final_reinstall_pass": True,
        "data_preservation_after_update_reinstall_pass": True,
        "data_preservation_after_uninstall_pass": True,
        "data_preservation_after_final_reinstall_pass": True,
        "all_lifecycle_gates_pass": True,
        "lifecycle_logs_sha256": "\n".join(
            [("d" * 64) + "  /var/log/c26-" + name for name in
             ("upgrade.log", "reinstall.log", "uninstall.log", "final-reinstall.log")]),
        "preservation_check_sha256": "c" * 64,
    }
    return {
        "state": "PASS",
        "method": method,
        "source_commit": "f" * 40,
        "installer_artifact_sha256": "a" * 64 if method == "deb" else "b" * 64,
        "runtime_self_test": True,
        "kitty_integration_pass": True,
        "desktop_evidence": {"no_swap": True},
        "lifecycle": lifecycle,
    }


def test_c26_lifecycle_acceptance_requires_both_installer_lifecycles():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import validate_lifecycle_evidence
    result = validate_lifecycle_evidence({"deb": _lifecycle_fixture("deb"),
                                          "shell": _lifecycle_fixture("shell")},
                                         "f" * 40, {"deb":"a" * 64,"shell":"b" * 64})
    assert result["lifecycle_acceptance_pass"] is True
    assert result["both_update_pass"] is True
    assert result["both_uninstall_pass"] is True
    assert result["both_data_preservation_pass"] is True
    assert result["both_final_reinstall_pass"] is True
    assert result["both_kitty_wayland_launch_pass"] is True
    assert result["kitty_session_tab_count"] == 5
    assert result["no_swap_after_final_reinstall"] is True


def test_c26_c25_source_manifest_binds_lifecycle_and_kitty_runtime_files():
    import pathlib
    s3 = pathlib.Path(__file__).resolve().parents[1]
    source = (s3 / "runtime" / "custoszv12" / "c25_live_executor.py").read_text()
    for path in (
        "runtime/custoszv12/c26_live_executor.py",
        "runtime/custoszv12/kitty/observer.py",
        "runtime/custoszv12/kitty/custoszv12-c26.session",
        "tests/test_c26_release_validator.py",
        "installer/uninstall-runtime.sh",
    ):
        assert path in source


def test_c26_lifecycle_acceptance_rejects_nonfunctional_voice_gui_and_systemd():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import validate_lifecycle_evidence
    shell = _lifecycle_fixture("shell")
    shell["lifecycle"]["final_runtime_self_test"]["voice_e2e_pass"] = False
    with pytest.raises(RuntimeError, match="RUNTIME_SMOKE_GATE_FAILED"):
        validate_lifecycle_evidence({"deb": _lifecycle_fixture("deb"), "shell": shell}, "f" * 40, {"deb":"a" * 64,"shell":"b" * 64})
    shell = _lifecycle_fixture("shell")
    shell["lifecycle"]["final_runtime_self_test"]["gui_wayland_runtime_launch_pass"] = False
    with pytest.raises(RuntimeError, match="RUNTIME_SMOKE_GATE_FAILED"):
        validate_lifecycle_evidence({"deb": _lifecycle_fixture("deb"), "shell": shell}, "f" * 40, {"deb":"a" * 64,"shell":"b" * 64})
    shell = _lifecycle_fixture("shell")
    shell["lifecycle"]["final_runtime_self_test"]["systemd_unit_load_pass"] = False
    with pytest.raises(RuntimeError, match="RUNTIME_SMOKE_GATE_FAILED"):
        validate_lifecycle_evidence({"deb": _lifecycle_fixture("deb"), "shell": shell}, "f" * 40, {"deb":"a" * 64,"shell":"b" * 64})


def test_c26_lifecycle_acceptance_rejects_missing_uninstall_or_preservation():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import validate_lifecycle_evidence
    deb = _lifecycle_fixture("deb")
    deb["lifecycle"]["uninstall_pass"] = False
    with pytest.raises(RuntimeError, match="LIFECYCLE_EVIDENCE_INCOMPLETE"):
        validate_lifecycle_evidence({"deb": deb, "shell": _lifecycle_fixture("shell")}, "f" * 40, {"deb":"a" * 64,"shell":"b" * 64})


def test_c26_lifecycle_acceptance_rejects_fake_runtime_or_kitty_boolean():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import validate_lifecycle_evidence
    shell = _lifecycle_fixture("shell")
    shell["lifecycle"]["final_runtime_self_test"]["kitty_wayland_session_launch_pass"] = False
    with pytest.raises(RuntimeError, match="RUNTIME_SMOKE_GATE_FAILED"):
        validate_lifecycle_evidence({"deb": _lifecycle_fixture("deb"), "shell": shell}, "f" * 40, {"deb":"a" * 64,"shell":"b" * 64})


def test_c26_lifecycle_acceptance_rejects_unbound_lifecycle_logs_or_data_receipt():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import validate_lifecycle_evidence
    deb = _lifecycle_fixture("deb")
    deb["lifecycle"]["preservation_check_sha256"] = "not-a-sha"
    with pytest.raises(RuntimeError, match="PRESERVATION_RECEIPT_HASH_INVALID"):
        validate_lifecycle_evidence({"deb": deb, "shell": _lifecycle_fixture("shell")}, "f" * 40, {"deb":"a" * 64,"shell":"b" * 64})


def test_c26_lifecycle_acceptance_rejects_swapped_installer_artifact_hash():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import validate_lifecycle_evidence
    with pytest.raises(RuntimeError, match="ARTIFACT_HASH_BINDING_MISMATCH"):
        validate_lifecycle_evidence(
            {"deb": _lifecycle_fixture("deb"), "shell": _lifecycle_fixture("shell")},
            "f" * 40,
            {"deb":"b" * 64, "shell":"a" * 64},
        )


def test_c26_lifecycle_acceptance_rejects_wrong_source_commit():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import validate_lifecycle_evidence
    with pytest.raises(RuntimeError, match="METHOD_OR_SOURCE_BINDING_INVALID"):
        validate_lifecycle_evidence(
            {"deb": _lifecycle_fixture("deb"), "shell": _lifecycle_fixture("shell")},
            "e" * 40,
            {"deb":"a" * 64, "shell":"b" * 64},
        )


def test_c26_kitty_remote_control_is_socket_only_for_runtime_verification():
    import pathlib
    source = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c26_live_executor.py"
    text = source.read_text()
    assert "--listen-on=unix:/tmp/c26-kitty.sock" in text
    assert "--override allow_remote_control=socket-only" in text
    assert "runuser -u c26tester -- env HOME=/home/c26tester /usr/bin/kitty @ --to unix:/tmp/c26-kitty.sock ls" in text
    assert "\nkitty @ --to unix:/tmp/c26-kitty.sock ls\n" not in text


def test_c26_plan_binds_exact_c25_report_and_installer_hashes(tmp_path, monkeypatch):
    import hashlib
    import json
    import pathlib
    import sys

    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime"))
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c06_c26_campaign_worker as worker

    monkeypatch.setattr(worker, "OUT", tmp_path)
    dist = tmp_path / "dist"
    dist.mkdir()
    report = tmp_path / "C25_INSTALLER_PARITY_VALIDATION.json"
    report.write_text(json.dumps({"status": "PASS", "source_commit": "a" * 40}))
    (dist / "LOUKSNA.deb").write_bytes(b"deb-v1")
    (dist / "LOUKSNA.sh").write_bytes(b"shell-v1")
    (dist / "CANONICAL_PAYLOAD_MANIFEST.json").write_bytes(b"manifest-v1")

    plan_id_1, plan_sha_1, plan_1 = worker.task_plan("C26", "b" * 40)
    assert plan_1["dependency_evidence"]["c25_report_sha256"] == hashlib.sha256(report.read_bytes()).hexdigest()

    report.write_text(json.dumps({"status": "PASS", "source_commit": "b" * 40}))
    (dist / "LOUKSNA.deb").write_bytes(b"deb-v2")
    (dist / "LOUKSNA.sh").write_bytes(b"shell-v2")
    (dist / "CANONICAL_PAYLOAD_MANIFEST.json").write_bytes(b"manifest-v2")
    plan_id_2, plan_sha_2, plan_2 = worker.task_plan("C26", "b" * 40)

    assert plan_id_1 != plan_id_2
    assert plan_sha_1 != plan_sha_2
    assert plan_1["dependency_evidence"] != plan_2["dependency_evidence"]


def test_v12_blocked_plan_is_not_retried_without_reopen(tmp_path, monkeypatch):
    import sqlite3
    import pathlib
    import sys

    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime"))
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c06_c26_campaign_worker as worker

    db_path = tmp_path / "v12.sqlite3"
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE v12_tasks (task_id TEXT, campaign_id TEXT, plan_id TEXT, state TEXT, updated_at TEXT)")
    db.execute("INSERT INTO v12_tasks VALUES ('blocked-task','LOUKSNA_METAGENTE_FIRST_20261123','same-plan','BLOCKED','2026-12-30T00:00:00Z')")
    db.commit()
    class Store:
        def _connect(self):
            connection = sqlite3.connect(db_path)
            connection.row_factory = sqlite3.Row
            return connection
    monkeypatch.setattr(worker, "CAMPAIGN", "LOUKSNA_METAGENTE_FIRST_20261123")
    blocked = worker.blocked_task_for_plan(Store(), "same-plan")
    assert blocked and blocked["task_id"] == "blocked-task"
    assert worker.blocked_task_for_plan(Store(), "changed-plan") is None


def test_c26_tcg_fallback_when_kvm_device_exists_but_service_user_cannot_open_it(monkeypatch):
    import errno
    import os
    import release_validator

    real_open = os.open
    def deny_kvm(path, flags, *args, **kwargs):
        if str(path) == "/dev/kvm":
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(release_validator.os, "open", deny_kvm)
    selected = detect_qemu_accelerator()
    assert selected["kvm_device_present"] is True
    assert selected["kvm_accessible"] is False
    assert selected["accelerator"] == "tcg"
    assert selected["accelerator_reason"] == "KVM_ACCESS_DENIED:13"


def test_c26_kvm_selected_only_when_device_can_be_opened(monkeypatch):
    import os
    import release_validator

    real_open = os.open
    def open_kvm(path, flags, *args, **kwargs):
        if str(path) == "/dev/kvm":
            return real_open("/dev/null", flags)
        return real_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(release_validator.os, "open", open_kvm)
    selected = detect_qemu_accelerator()
    assert selected["kvm_device_present"] is True
    assert selected["kvm_accessible"] is True
    assert selected["accelerator"] == "kvm"


def test_c26_qemu_tcg_arguments_are_supported_without_host_cpu_passthrough():
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c26_live_executor as executor
    assert executor.qemu_acceleration_args("tcg") == ["-accel", "tcg,thread=multi", "-cpu", "max"]
    assert executor.qemu_acceleration_args("kvm") == ["-accel", "kvm", "-cpu", "host"]


def test_c26_release_validator_requires_recorded_actual_accelerator(tmp_path):
    for n in ("deb", "sh", "manifest"):
        (tmp_path / n).write_text(n)
    validator = IndependentReleaseValidator(deb_path=tmp_path/"deb", shell_path=tmp_path/"sh", manifest_path=tmp_path/"manifest")
    base = {"clean_vm_installations":{k:{"state":"PASS","target_os":"Debian GNU/Linux 13","desktop":"KDE Plasma","display_protocol":"Wayland","native_wayland":True} for k in ("deb","shell")},
        "functional_parity":True,"independent_environments":True}
    assert validator.validate_report(base)["status"] == "BLOCKED"
    base["virtualization"]={"accelerator":"tcg","accelerator_used":"tcg","qemu_instance_accelerators":["tcg","tcg"],"x11_substitution_used":False}
    assert validator.validate_report(base)["status"] == "PASS"



def test_c26_qemu_start_records_and_uses_the_selected_tcg_accelerator(tmp_path, monkeypatch):
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c26_live_executor as executor

    calls = []
    class Process:
        pass
    monkeypatch.setattr(executor, "QEMU", "/usr/bin/qemu-system-x86_64")
    monkeypatch.setattr(executor, "QEMU_ACCELERATORS_USED", [])
    monkeypatch.setattr(executor, "subprocess", __import__("subprocess"))
    monkeypatch.setattr(executor.subprocess, "Popen", lambda cmd, **kwargs: (calls.append(cmd) or Process()))
    monkeypatch.setattr("release_validator.detect_qemu_accelerator", lambda: {
        "accelerator":"tcg","kvm_device_present":True,"kvm_accessible":False,
        "accelerator_reason":"KVM_ACCESS_DENIED:13"})
    disk = tmp_path / "vm.qcow2"
    disk.write_bytes(b"fixture")
    process, log = executor.qemu_start(disk, "11111111-2222-3333-4444-555555555555",
        tmp_path / "vm.serial", tmp_path / "vm.qga", with_hostshare=False)
    log.close()
    assert calls
    args = calls[0]
    assert "-accel" in args and args[args.index("-accel") + 1] == "tcg,thread=multi"
    assert "-cpu" in args and args[args.index("-cpu") + 1] == "max"
    assert "-enable-kvm" not in args
    assert executor.QEMU_ACCELERATORS_USED == ["tcg"]


def test_c26_whisper_voice_e2e_forces_spanish_recognition():
    import pathlib
    source = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c26_live_executor.py"
    text = source.read_text()
    command = '"$ROOT/bin/whisper-cli" -m "$ROOT/models/ggml-tiny.bin" -l es -f /var/log/c26-voice-e2e.wav -nt -np'
    assert command in text
    assert "grep -Eiq 'prueba|voz|LOUKSNA|español|espanol'" in text


def test_c26_sha_helper_hashes_in_memory_bytes_for_runtime_smoke_receipts():
    import hashlib
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    from c26_live_executor import sha
    payload = b"C26_RUNTIME_KITTY_SELF_TEST_PASS"
    assert sha(payload) == hashlib.sha256(payload).hexdigest()
    assert sha(bytearray(payload)) == hashlib.sha256(payload).hexdigest()


def test_c26_deb_upgrade_baseline_avoids_recompressing_nested_payload_and_keeps_failure_diagnostics():
    import pathlib
    s3 = pathlib.Path(__file__).resolve().parents[1]
    source = (s3 / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    assert "dpkg-deb --raw-extract /mnt/host/LOUKSNA.deb" in source
    assert "dpkg-deb --build --root-owner-group -Znone" in source
    assert source.count("; then\n  :\nelse\n  rc=$?") >= 4
    assert "if ! dpkg-deb --raw-extract" not in source
    for marker in (
        "c26-baseline-extract.log",
        "c26-baseline-build.log",
        "c26-baseline-install.log",
        "C26_BASELINE_EXTRACT_FAILED",
        "C26_BASELINE_BUILD_FAILED",
        "C26_BASELINE_INSTALL_FAILED",
        "C26_DEB_UPGRADE_FAILED",
        "df -h / /var/tmp",
        "df -i / /var/tmp",
        "free -h",
    ):
        assert marker in source


def _write_c25_binding_fixture(tmp_path, *, source_commit, current_head):
    import hashlib
    import json
    dist = tmp_path / "dist"
    dist.mkdir(exist_ok=True)
    deb = b"deb-current"
    shell = b"shell-current"
    payload = b"payload-archive-current"
    for name, data in (("LOUKSNA.deb", deb), ("LOUKSNA.sh", shell), ("payload.tar.gz", payload)):
        (dist / name).write_bytes(data)
    manifest_obj = {
        "schema": "louksna.canonical-payload.v1",
        "source_commit": source_commit,
        "manifest_sha256": "c" * 64,
        "payload_archive_sha256": hashlib.sha256(payload).hexdigest(),
        "file_count": 20,
        "files": [],
    }
    manifest_path = dist / "CANONICAL_PAYLOAD_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest_obj, sort_keys=True))
    manifest_file_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    report = {
        "status": "PASS",
        "source_commit": source_commit,
        "manifest": {
            "source_commit": source_commit,
            "manifest_sha256": manifest_file_sha,
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
            "file_count": 20,
        },
        "installer_artifacts": {
            "deb_sha256": hashlib.sha256(deb).hexdigest(),
            "shell_sha256": hashlib.sha256(shell).hexdigest(),
            "manifest_sha256": manifest_obj["manifest_sha256"],
            "payload_archive_sha256": manifest_obj["payload_archive_sha256"],
            "file_count": 20,
        },
    }
    (tmp_path / "C25_INSTALLER_PARITY_VALIDATION.json").write_text(json.dumps(report))
    return report


def test_v12_worker_reopens_c25_and_finalizes_bound_stale_c26_task(tmp_path, monkeypatch):
    import json
    import pathlib
    import sqlite3
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime"))
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c06_c26_campaign_worker as worker

    monkeypatch.setattr(worker, "OUT", tmp_path)
    current = "a" * 40
    _write_c25_binding_fixture(tmp_path, source_commit="b" * 40, current_head=current)
    task_id = "stale-c26-task"
    c26 = {
        "condition_id": "C26", "status": "BLOCKED", "task_id": task_id,
        "source_commit": current,
        "failure": "C26_INSTALLER_SOURCE_COMMIT_NOT_CURRENT:" + "b" * 40,
    }
    (tmp_path / "C26_INDEPENDENT_RELEASE_VALIDATION.json").write_text(json.dumps(c26))
    db_path = tmp_path / "v12.sqlite3"
    db = sqlite3.connect(db_path)
    db.execute("CREATE TABLE v12_tasks (task_id TEXT,campaign_id TEXT,plan_id TEXT,state TEXT,created_at TEXT)")
    db.execute("CREATE TABLE v12_failures (failure_id TEXT,campaign_id TEXT,condition_id TEXT,classification TEXT,state TEXT)")
    db.execute("INSERT INTO v12_tasks VALUES (?,?,?,?,?)", (
        task_id, worker.CAMPAIGN, "C26_V12_PLAN_OLD", "ACTIVE", "2026-12-30T00:00:00Z"))
    db.commit()
    db.close()

    class Store:
        def _connect(self):
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            return conn

    class Controller:
        def __init__(self):
            self.states = {"C25": "PASS", "C26": "IN_PROGRESS"}
            self.reopened = []
        def status(self):
            return {"conditions": [
                {"condition_id": key, "state": value}
                for key, value in self.states.items()
            ]}
        def reopen(self, condition_id, reason):
            self.reopened.append((condition_id, reason))
            self.states["C25"] = "REOPENED"
            self.states["C26"] = "REOPENED"
            return 24

    finished = []
    class FakeScheduler:
        def __init__(self, controller):
            self.controller = controller
        def finish(self, tid, state):
            finished.append((tid, state))
            with sqlite3.connect(db_path) as conn:
                conn.execute("UPDATE v12_tasks SET state=? WHERE task_id=?", (state, tid))

    class FakeFailureRegistry:
        def __init__(self, controller):
            pass
        def record(self, cid, classification, evidence_sha256, attempt_id, root_cause):
            assert cid == "C26"
            assert classification == "C26_C25_INSTALLER_RECEIPT_STALE_AFTER_SOURCE_HEAD_CHANGE"
            assert len(evidence_sha256) == 64
            with sqlite3.connect(db_path) as conn:
                conn.execute("INSERT INTO v12_failures VALUES (?,?,?,?,?)", (
                    "failure-1", worker.CAMPAIGN, cid, classification, "OPEN"))

    monkeypatch.setattr(worker, "BoundedMissionScheduler", FakeScheduler)
    monkeypatch.setattr(worker, "FailureRegistry", FakeFailureRegistry)
    controller = Controller()
    store = Store()
    assert worker.reopen_stale_c25_dependency(store, controller, current) is True
    assert finished == [(task_id, "BLOCKED")]
    assert controller.reopened == [
        ("C25", "C25_PASS_RECEIPT_OR_INSTALLERS_STALE_FOR_CURRENT_SOURCE_HEAD")
    ]
    assert controller.states["C25"] == "REOPENED"
    assert controller.states["C26"] == "REOPENED"
    with store._connect() as conn:
        assert conn.execute("SELECT state FROM v12_tasks WHERE task_id=?", (task_id,)).fetchone()[0] == "BLOCKED"
        assert conn.execute("SELECT COUNT(*) FROM v12_failures WHERE state='OPEN'").fetchone()[0] == 1


def test_v12_worker_finalizes_task_id_bound_active_c26_when_c25_already_reopened(tmp_path, monkeypatch):
    import json
    import pathlib
    import sqlite3
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime"))
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c06_c26_campaign_worker as worker

    monkeypatch.setattr(worker, "OUT", tmp_path)
    current = "a" * 40
    prior = "b" * 40
    _write_c25_binding_fixture(tmp_path, source_commit=prior, current_head=current)
    task_id = "active-c26-after-c25-reopen"
    c26 = {
        "condition_id": "C26",
        "status": "PASS",
        "task_id": task_id,
        "source_commit": prior,
        "artifacts": {
            "deb_sha256": "d" * 64,
            "shell_sha256": "e" * 64,
            "payload_sha256": "f" * 64,
        },
    }
    c26_path = tmp_path / "C26_INDEPENDENT_RELEASE_VALIDATION.json"
    c26_path.write_text(json.dumps(c26, sort_keys=True))
    db_path = tmp_path / "v12-reopened.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE v12_tasks (task_id TEXT,campaign_id TEXT,plan_id TEXT,state TEXT,created_at TEXT)")
        db.execute("CREATE TABLE v12_failures (failure_id TEXT,campaign_id TEXT,condition_id TEXT,classification TEXT,state TEXT)")
        db.execute("INSERT INTO v12_tasks VALUES (?,?,?,?,?)", (
            task_id, worker.CAMPAIGN, "C26_V12_PLAN_PRIOR_HEAD", "ACTIVE", "2026-12-31T00:00:00Z"))

    class Store:
        def _connect(self):
            db = sqlite3.connect(db_path)
            db.row_factory = sqlite3.Row
            return db

    class Controller:
        def status(self):
            return {"conditions": [
                {"condition_id": "C25", "state": "REOPENED"},
                {"condition_id": "C26", "state": "REOPENED"},
            ]}

    finished = []
    class FakeScheduler:
        def __init__(self, controller):
            pass
        def finish(self, tid, state):
            finished.append((tid, state))
            with sqlite3.connect(db_path) as db:
                db.execute("UPDATE v12_tasks SET state=? WHERE task_id=?", (state, tid))

    class FakeFailureRegistry:
        def __init__(self, controller):
            pass
        def record(self, cid, classification, evidence_sha256, attempt_id, root_cause):
            assert cid == "C26"
            assert classification == "C26_C25_DEPENDENCY_REOPENED_WITH_ACTIVE_TASK"
            assert len(evidence_sha256) == 64
            with sqlite3.connect(db_path) as db:
                db.execute("INSERT INTO v12_failures VALUES (?,?,?,?,?)", (
                    "failure-reopened-c26", worker.CAMPAIGN, cid, classification, "OPEN"))

    monkeypatch.setattr(worker, "BoundedMissionScheduler", FakeScheduler)
    monkeypatch.setattr(worker, "FailureRegistry", FakeFailureRegistry)
    store = Store()
    assert worker.reopen_stale_c25_dependency(store, Controller(), current) is True
    assert finished == [(task_id, "BLOCKED")]
    with store._connect() as db:
        row = db.execute("SELECT state FROM v12_tasks WHERE task_id=?", (task_id,)).fetchone()
        assert row["state"] == "BLOCKED"
        failure = db.execute("SELECT classification,state FROM v12_failures").fetchone()
        assert tuple(failure) == ("C26_C25_DEPENDENCY_REOPENED_WITH_ACTIVE_TASK", "OPEN")
    # The original PASS report is not rewritten: it remains attributable to the prior SHA.
    preserved = json.loads(c26_path.read_text())
    assert preserved["status"] == "PASS"
    assert preserved["source_commit"] == prior
    assert preserved["task_id"] == task_id


def test_v12_worker_keeps_current_c25_pass_when_exact_source_and_manifest_digests_match(tmp_path, monkeypatch):
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime"))
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c06_c26_campaign_worker as worker
    monkeypatch.setattr(worker, "OUT", tmp_path)
    head = "a" * 40
    _write_c25_binding_fixture(tmp_path, source_commit=head, current_head=head)
    class Store:
        def _connect(self):
            raise AssertionError("current C25 PASS must not query active tasks")
    class Controller:
        def status(self):
            return {"conditions": [{"condition_id":"C25","state":"PASS"}]}
    assert worker.reopen_stale_c25_dependency(Store(), Controller(), head) is False


def test_v12_worker_reopens_c25_when_manifest_payload_or_deb_sha_is_stale(tmp_path, monkeypatch):
    import json
    import pathlib
    import sys
    s3 = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(s3 / "runtime"))
    sys.path.insert(0, str(s3 / "runtime" / "custoszv12"))
    import c06_c26_campaign_worker as worker
    monkeypatch.setattr(worker, "OUT", tmp_path)
    head = "a" * 40
    _write_c25_binding_fixture(tmp_path, source_commit=head, current_head=head)
    dist = tmp_path / "dist"
    (dist / "LOUKSNA.deb").write_bytes(b"tampered-deb")
    import sqlite3
    db_path = tmp_path / "empty-v12.sqlite3"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE v12_tasks (task_id TEXT,campaign_id TEXT,plan_id TEXT,state TEXT,created_at TEXT)")
        conn.execute("CREATE TABLE v12_failures (failure_id TEXT,campaign_id TEXT,condition_id TEXT,classification TEXT,state TEXT)")
    class Store:
        def _connect(self):
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            return conn
    class Controller:
        def __init__(self):
            self.reopened = []
        def status(self):
            return {"conditions": [{"condition_id":"C25","state":"PASS"}]}
        def reopen(self, cid, reason):
            self.reopened.append((cid,reason))
            return 24
    c = Controller()
    assert worker.reopen_stale_c25_dependency(Store(), c, head) is True
    assert c.reopened == [("C25", "C25_PASS_RECEIPT_OR_INSTALLERS_STALE_FOR_CURRENT_SOURCE_HEAD")]
