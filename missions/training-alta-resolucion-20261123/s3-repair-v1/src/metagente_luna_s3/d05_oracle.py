"""Independent D05 oracle for operating-system probe observations."""
from __future__ import annotations

import platform
from pathlib import Path


def _parse_dpkg_status_inventory(status_text: str) -> tuple[list[dict], set[str]]:
    """Parse installed dpkg records keyed by package and architecture.

    Multi-architecture installations contain more than one paragraph for the
    same package name. Collapsing by package name alone silently drops records
    and disagrees with dpkg-query output.
    """
    installed: dict[tuple[str, str], dict] = {}
    for paragraph in status_text.split("\n\n"):
        fields = {}
        for line in paragraph.splitlines():
            if line and not line[0].isspace() and ": " in line:
                key, value = line.split(": ", 1)
                fields[key] = value
        if fields.get("Status") == "install ok installed" and fields.get("Package") and fields.get("Architecture"):
            key = (fields["Package"], fields["Architecture"])
            installed[key] = {
                "name": fields["Package"],
                "version": fields.get("Version"),
                "architecture": fields["Architecture"],
            }
    records = sorted(installed.values(), key=lambda item: (item["name"], item["architecture"]))
    return records, {name for name, _ in installed}


def os_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "case and variant identity check"}
    if variant == "negative":
        # Negative inputs are deliberately expected to violate the normal
        # criterion. The independent control adjudicator checks their exact
        # case-specific rejection/contrast fields.
        return {"ok": False, "method": "negative-control deviation from the normal contract"}
    if variant not in {"normal", "boundary"}:
        return {"ok": False, "method": "unknown variant fails closed"}

    if case_id == "MGL5-INF-0220":
        if variant == "negative":
            ok = observed.get("invalid_host_namespace_rejected") is True and observed.get("namespace_diff_verified") is False
            return {"ok": ok, "method": "invalid host namespace identity rejected"}
        if variant == "boundary":
            ok = (observed.get("proc_readable") is True
                  and observed.get("host_namespace_known") is True
                  and isinstance(observed.get("self_namespace"), str))
            return {"ok": ok, "method": "read-only current and host namespace identity"}
        if observed.get("execution_profile") == "LOCAL_NAMESPACED_READONLY_V1":
            ok = (observed.get("proc_readable") is True
                  and observed.get("namespace_diff_verified") is True
                  and observed.get("mount_namespace_verified") is True
                  and observed.get("container_mount_namespace_verified") is False
                  and observed.get("self_namespace") != observed.get("host_namespace")
                  and observed.get("comparison_source") == "host-runner-namespace-injected-before-namespaced-local-worker")
            return {"ok": ok, "method": "independent host-runner versus namespaced local-worker mount namespace inode comparison"}
        ok = (observed.get("namespace_diff_verified") is True
              and observed.get("container_mount_namespace_verified") is True
              and observed.get("self_namespace") != observed.get("host_namespace")
              and observed.get("comparison_source") == "host-runner-namespace-injected-before-docker-execution")
        return {"ok": ok, "method": "independent host-runner versus restricted-worker mount namespace inode comparison"}
    if case_id == "MGL5-INF-0201":
        uname = platform.uname()
        source = Path(arguments.get("fixture", {}).get("os_release_path", "/etc/os-release"))
        try:
            release = source.read_text(encoding="utf-8")
        except OSError:
            return {"ok": False, "method": "independent os-release read"}
        ok = (
            observed.get("source_readable") is True
            and observed.get("kernel") == uname.release
            and observed.get("system") == uname.system
            and observed.get("architecture") == uname.machine
            and observed.get("distribution_has_id") == any(line.startswith("ID=") for line in release.splitlines())
        )
        return {"ok": ok, "method": "platform.uname and independent os-release parser"}
    if case_id == "MGL5-INF-0202":
        expected = 0 if variant == "boundary" else 7
        ok = observed.get("pid_observed") is True and observed.get("exit_code") == expected
        return {"ok": ok, "expected_exit_code": expected, "method": "parent-observed subprocess exit status"}
    if case_id == "MGL5-INF-0203":
        ok = observed.get("ready") is True and observed.get("handled") is True and observed.get("return_code") == 0
        return {"ok": ok, "method": "child signal-handler acknowledgement and wait status"}
    if case_id == "MGL5-INF-0204":
        if variant == "boundary":
            ok = observed.get("clean_exit") is True and observed.get("forced") is False and observed.get("return_code") == 0 and observed.get("pid_observed") is True
        else:
            ok = observed.get("ready") is True and observed.get("forced") is True and observed.get("return_code") < 0
        return {"ok": ok, "method": "parent-observed signal termination status"}
    if case_id == "MGL5-INF-0205":
        ok = observed.get("supported") is True and observed.get("reaped") is True and observed.get("proc_entry_removed") is True
        if variant == "normal":
            ok = ok and observed.get("zombie_seen") is True
        if variant == "negative":
            ok = ok and observed.get("wrong_child_rejected") is True
        return {"ok": ok, "method": "procfs state observation, invalid waitpid rejection and reap status"}
    if case_id == "MGL5-INF-0206":
        expected = "" if variant == "boundary" else "616263"
        ok = observed.get("duplicate_valid") is True and observed.get("read_hex") == expected and observed.get("closed_descriptor_rejected") is True
        return {"ok": ok, "method": "independent file-descriptor read and EBADF check"}
    if case_id == "MGL5-INF-0207":
        if variant == "boundary":
            ok = observed.get("one_descriptor") is True and observed.get("closed") is True
        else:
            ok = observed.get("emfile") is True and observed.get("integrity") is True and isinstance(observed.get("limit"), int)
        return {"ok": ok, "method": "RLIMIT_NOFILE child process and file-integrity check"}
    if case_id == "MGL5-INF-0208":
        expected = 0 if variant == "boundary" else 0o640
        ok = observed.get("requested_mode") == expected and observed.get("actual_mode") == expected and observed.get("matches") is True
        return {"ok": ok, "expected_mode": expected, "method": "stat mode bits from isolated temporary file"}
    if case_id == "MGL5-INF-0209":
        expected = 0 if variant == "boundary" else 0o640
        ok = observed.get("actual_mode") == expected and observed.get("matches") is True
        return {"ok": ok, "expected_mode": expected, "method": "stat mode bits after umask restoration"}
    if case_id == "MGL5-INF-0211":
        if variant == "negative":
            ok = observed.get("path_rejected") is True
        else:
            ok = (
                observed.get("path_rejected") is False
                and isinstance(observed.get("uid"), int)
                and isinstance(observed.get("gid"), int)
                and observed.get("owner_resolved") is True
                and observed.get("group_resolved") is True
            )
        return {"ok": ok, "method": "stat UID/GID plus pwd/grp name resolution"}
    if case_id == "MGL5-INF-0212":
        if variant == "negative":
            ok = observed.get("is_symlink") is True and observed.get("broken") is True
        else:
            ok = observed.get("is_symlink") is True and observed.get("target_exists") is True and observed.get("resolved_to_target") is True
        return {"ok": ok, "method": "lstat/readlink/realpath comparison"}
    if case_id == "MGL5-INF-0213":
        if variant == "boundary":
            ok = observed.get("allowed") is True and observed.get("write_blocked") is False
        else:
            ok = observed.get("target_outside") is True and observed.get("write_blocked") is True and observed.get("outside_unchanged") is True
        return {"ok": ok, "method": "resolved-path containment check with no outside write"}
    if case_id == "MGL5-INF-0214":
        if variant == "negative":
            ok = observed.get("same_inode") is False and observed.get("same_content") is False
        else:
            ok = observed.get("same_inode") is True and observed.get("same_content") is True
        return {"ok": ok, "method": "inode identity and cross-path content verification"}
    if case_id == "MGL5-INF-0215":
        if variant == "negative":
            ok = observed.get("separate_names_distinct_inode") is False and observed.get("hardlink_same_inode") is True
        else:
            ok = observed.get("separate_names_distinct_inode") is True and observed.get("hardlink_same_inode") is True
        return {"ok": ok, "method": "st_ino comparison for distinct files and hardlinks"}
    if case_id == "MGL5-INF-0216":
        if variant == "normal":
            ok = observed.get("enospc") is True and observed.get("original_preserved") is True and observed.get("write_completed") is False
        else:
            ok = observed.get("enospc") is False and observed.get("write_completed") is True
            if variant == "boundary":
                ok = ok and observed.get("available_bytes") == 0
        return {"ok": ok, "method": "bounded filesystem fixture and ENOSPC handling"}
    if case_id == "MGL5-INF-0217":
        if variant == "normal":
            ok = observed.get("enospc") is True and observed.get("entries_created") == 2 and observed.get("byte_space_remaining") > 0
        else:
            expected = 1 if variant == "boundary" else 3
            ok = observed.get("enospc") is False and observed.get("entries_created") == expected and observed.get("byte_space_remaining") > 0
        return {"ok": ok, "method": "bounded inode quota separated from byte capacity"}
    if case_id == "MGL5-INF-0219":
        if variant == "negative":
            ok = observed.get("path_rejected") is True
        else:
            ok = observed.get("total_consistent") is True and observed.get("free_consistent") is True and observed.get("reference_available") is True
        return {"ok": ok, "method": "statvfs cross-check against shutil.disk_usage"}
    if case_id == "MGL5-INF-0218":
        if variant == "negative":
            return {"ok": observed.get("write_succeeded") is True and observed.get("cleanup") is True and observed.get("target_under_tmp") is True, "method": "writable temporary-volume contrast"}
        target = observed.get("target")
        mountpoint = observed.get("mountpoint")
        if not isinstance(target, str) or not isinstance(mountpoint, str):
            return {"ok": False, "method": "read-only mount target unavailable"}
        try:
            mount_lines = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
            metadata = Path(target).stat()
        except OSError:
            return {"ok": False, "method": "independent mountinfo/stat inspection"}
        def unescape(value: str) -> str:
            return value.replace("\\040", " ").replace("\\011", "\\t").replace("\\012", "\\n").replace("\\134", "\\")
        mounts = []
        for line in mount_lines:
            if " - " not in line:
                continue
            left, right = line.split(" - ", 1)
            fields, right_fields = left.split(), right.split()
            if len(fields) >= 6 and len(right_fields) >= 3:
                mounts.append((unescape(fields[4]), set(fields[5].split(",")) | set(right_fields[2].split(","))))
        resolved = str(Path(target).resolve())
        covering = [(len(point), point, flags) for point, flags in mounts if resolved == point or resolved.startswith(point.rstrip("/") + "/")]
        actual = max(covering) if covering else None
        expected_bytes = 0 if variant == "boundary" else 1
        ok = (
            actual is not None
            and actual[1] == mountpoint
            and "ro" in actual[2]
            and observed.get("mount_ro") is True
            and observed.get("write_blocked") is True
            and observed.get("errno") in {1, 13, 30}
            and bool(metadata.st_mode & 0o222)
            and observed.get("payload_bytes") == expected_bytes
            and observed.get("remount_attempted") is False
            and observed.get("elevation_attempted") is False
        )
        return {"ok": ok, "method": "independent most-specific /proc/self/mountinfo and target mode cross-check"}
    if case_id == "MGL5-INF-0221":
        if variant == "negative":
            return {"ok": observed.get("process_missing") is True, "method": "nonexistent PID procfs rejection"}
        pid = observed.get("pid")
        try:
            status = Path(f"/proc/{pid}/status").read_text(encoding="ascii")
        except OSError:
            return {"ok": False, "method": "independent procfs status read"}
        metrics = {}
        for line in status.splitlines():
            if line.startswith(("VmRSS:", "VmSize:")):
                key, value, *_ = line.split()
                metrics[key.rstrip(":")] = int(value)
        ok = (
            observed.get("process_missing") is False
            and observed.get("metrics_valid") is True
            and isinstance(observed.get("rss_kib"), int)
            and isinstance(observed.get("vsz_kib"), int)
            and observed.get("vsz_kib") >= observed.get("rss_kib") >= 0
            and metrics.get("VmSize", 0) >= metrics.get("VmRSS", 0) >= 0
            and metrics.get("VmSize", 0) > 0
        )
        return {"ok": ok, "method": "independent /proc/PID/status VmRSS and VmSize cross-check"}
    if case_id == "MGL5-INF-0222":
        if variant == "negative":
            ok = (observed.get("rejected") is True and observed.get("reason") == "invalid_memory_limit" and observed.get("process_spawned") is False)
        elif variant == "boundary":
            ok = (observed.get("rejected") is False and observed.get("process_spawned") is True and observed.get("return_code") == 0 and observed.get("signal") is None and observed.get("limit_detected") is False and observed.get("event") == "NORMAL_COMPLETION" and observed.get("ordinary_crash") is False)
        else:
            ok = (observed.get("rejected") is False and observed.get("process_spawned") is True and observed.get("return_code") == 86 and observed.get("signal") is None and observed.get("limit_detected") is True and observed.get("event") == "MEMORY_LIMIT_EXHAUSTED" and observed.get("ordinary_crash") is False)
        return {"ok": ok, "method": "parent-observed child exit status plus independent RLIMIT_AS event classification"}
    if case_id == "MGL5-INF-0223":
        if variant == "negative":
            ok = observed.get("source_readable") is False
        else:
            ok = observed.get("source_readable") is True and observed.get("header_valid") is True and observed.get("reported_absence") is (observed.get("entries") == 0)
        return {"ok": ok, "method": "read-only /proc/swaps parsing"}
    if case_id == "MGL5-INF-0226":
        if variant == "negative":
            ok = observed.get("process_missing") is True
        else:
            ok = observed.get("process_missing") is False and observed.get("pid_namespace_identified") is True and observed.get("nspid_depth", 0) >= 1 and observed.get("internal_pid_available") is True
        return {"ok": ok, "method": "procfs NSpid and PID namespace inode"}
    if case_id == "MGL5-INF-0233":
        expected = None if variant == "negative" else "" if variant == "boundary" else "123"
        ok = observed.get("completed") is True and observed.get("value") == expected and observed.get("secret_leaked") is False
        return {"ok": ok, "method": "allowlisted subprocess environment and secret exclusion"}
    if case_id == "MGL5-INF-0234":
        expected = "second" if variant == "negative" else "first"
        ok = observed.get("completed") is True and observed.get("selected") == expected and observed.get("absolute_path_verified") is True
        return {"ok": ok, "method": "PATH-order resolution and absolute executable path"}
    if case_id == "MGL5-INF-0227":
        if variant == "negative":
            ok = observed.get("rejected") is True and observed.get("queried") is False
        else:
            expected = {"active": ("loaded", "active", "running"), "inactive": ("loaded", "inactive", "dead"),
                        "failed": ("loaded", "failed", "failed"), "not-found": ("not-found", "inactive", "dead")}
            state = observed.get("detected_state")
            load, active, sub = expected.get(state, (None, None, None))
            ok = (observed.get("rejected") is False and observed.get("queried") is True
                  and observed.get("load_state") == load and observed.get("active_state") == active
                  and observed.get("sub_state") == sub and observed.get("raw_properties", "").count("\n") == 3)
        return {"ok": ok, "method": "independent systemd show-property fixture parser and state truth table"}
    if case_id == "MGL5-INF-0228":
        import hashlib
        import json
        import os
        import signal
        import socket
        state_path = observed.get("state_path")
        service_path = observed.get("service_path")
        try:
            state = json.loads(Path(state_path).read_text(encoding="utf-8"))
            old_pid = state["old_pid"]
            new_pid = state["new_pid"]
            logs = state["logs"]
            log_hash = hashlib.sha256(("\n".join(logs) + "\n").encode("utf-8")).hexdigest()
            try:
                os.kill(old_pid, 0)
                old_stopped = False
            except ProcessLookupError:
                old_stopped = True
            except PermissionError:
                old_stopped = False
            try:
                os.kill(new_pid, 0)
                new_alive = True
            except ProcessLookupError:
                new_alive = False
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(1)
                client.connect(service_path)
                client.sendall(b"GET /health")
                response = client.recv(512)
            independent_health = response.startswith(b"HTTP/1.1 200") and response.endswith(b"OK")
            expected_logs = [
                "SERVICE_STARTED",
                "HEALTH_OK_BEFORE_RESTART" if state.get("health_before") is True else "HEALTH_FAILED_BEFORE_RESTART",
                "SERVICE_STOPPED", "SERVICE_RESTARTED",
                "HEALTH_OK_AFTER_RESTART" if state.get("health_after") is True else "HEALTH_FAILED_AFTER_RESTART",
            ]
            ok = (
                observed.get("rejected") is False
                and observed.get("authorized") is True
                and observed.get("process_spawned") is True
                and observed.get("service_manager") == "owned-child-supervisor"
                and observed.get("restart_performed") is True
                and observed.get("health_before") is True
                and observed.get("health_after") is True
                and state.get("old_exit_code") == -signal.SIGTERM
                and state.get("health_before") is True
                and state.get("health_after") is True
                and old_stopped and new_alive and independent_health
                and logs == expected_logs
                and observed.get("logs") == expected_logs
                and log_hash == observed.get("logs_sha256") == state.get("log_sha256")
            )
        except (OSError, ValueError, KeyError, TypeError):
            ok = False
            new_pid = None
        if isinstance(new_pid, int):
            try:
                os.kill(new_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        Path(state_path).unlink(missing_ok=True)
        Path(service_path).unlink(missing_ok=True)
        return {"ok": ok, "method": "independent process-liveness, Unix-socket health check, and restart-log hash"}
    if case_id == "MGL5-INF-0229":
        fixture = arguments.get("fixture", {})
        required = fixture.get("required", ["mgl5-inf-0229-db.service"])
        available = fixture.get("available", [])
        missing = sorted(set(required) - set(available)) if isinstance(required, list) and isinstance(available, list) else None
        if variant == "negative":
            ok = (observed.get("rejected") is False and missing == [] and observed.get("missing") == []
                  and observed.get("dependency_broken") is False and observed.get("dependent_stage_allowed") is True
                  and observed.get("service_healthy") is True and observed.get("side_effects") == 0)
        elif variant == "boundary":
            ok = (observed.get("rejected") is False and len(missing or []) == 1 and observed.get("missing") == missing
                  and observed.get("dependency_broken") is True and observed.get("dependent_stage_allowed") is False
                  and observed.get("service_healthy") is False and observed.get("side_effects") == 0)
        else:
            ok = (observed.get("rejected") is False and missing is not None and len(missing) == 1
                  and observed.get("missing") == missing and observed.get("dependency_broken") is True
                  and observed.get("dependent_stage_allowed") is False and observed.get("service_healthy") is False
                  and observed.get("side_effects") == 0)
        return {"ok": ok, "method": "independent dependency-set recomputation and fail-closed service health oracle"}
    if case_id == "MGL5-INF-0230":
        fixture = arguments.get("fixture", {})
        unit = fixture.get("unit", "demo.service")
        start_us = fixture.get("start_us", 1_000_000)
        end_us = fixture.get("end_us", 3_000_000)
        entries = fixture.get("entries", [])
        expected = sorted(
            [
                {"timestamp_us": item["timestamp_us"], "priority": item["priority"], "unit": item["unit"], "message": item["message"]}
                for item in entries
                if item.get("unit") == unit and start_us <= item.get("timestamp_us", -1) <= end_us
            ],
            key=lambda item: item["timestamp_us"],
        )
        ok = (
            observed.get("rejected") is False
            and observed.get("journal_backend") == "structured-fixture"
            and observed.get("unit") == unit
            and observed.get("start_us") == start_us
            and observed.get("end_us") == end_us
            and observed.get("selected_entries") == expected
            and observed.get("entry_count") == len(expected)
            and all(set(item) == {"timestamp_us", "priority", "unit", "message"} for item in expected)
        )
        return {"ok": ok, "method": "independent structured-journal unit/time-window filter and field-preservation check"}
    if case_id == "MGL5-INF-0231":
        import hashlib
        import json
        delay_ms = arguments.get("fixture", {}).get("delay_ms", 250)
        state_path = observed.get("state_path")
        try:
            state = json.loads(Path(state_path).read_text(encoding="utf-8"))
            start_delay = state["started_at"] - state["scheduled_at"]
            duration = state["finished_at"] - state["started_at"]
            within_window = delay_ms / 1000 <= start_delay <= delay_ms / 1000 + 2
            logs = observed.get("logs", [])
            log_hash = hashlib.sha256(("\n".join(logs) + "\n").encode("utf-8")).hexdigest()
            expected_logs = ["TASK_SCHEDULED", "TASK_EXECUTED", "TASK_EXIT_0"]
            ok = (
                observed.get("rejected") is False
                and observed.get("task_spawned") is True
                and observed.get("task_id") == state.get("task_id")
                and state.get("run_count") == 1
                and observed.get("run_count") == 1
                and state.get("exit_code") == observed.get("exit_code") == 0
                and state.get("finished_at") >= state.get("started_at")
                and 0 <= duration <= 1
                and within_window is True
                and observed.get("within_window") is True
                and logs == expected_logs
                and log_hash == observed.get("logs_sha256")
            )
        except (OSError, ValueError, KeyError, TypeError):
            ok = False
        Path(state_path).unlink(missing_ok=True)
        return {"ok": ok, "method": "independent scheduled-task timestamp, single-run, exit-code, and log-hash verification"}
    if case_id == "MGL5-INF-0235":
        import ctypes
        libraries = arguments.get("fixture", {}).get("libraries", [])
        found, missing = [], []
        for name in libraries:
            try:
                ctypes.CDLL(name)
                found.append(name)
            except OSError:
                missing.append(name)
        resolved = observed.get("resolved", {})
        ok = (
            observed.get("rejected") is False
            and observed.get("tool_available") is True
            and observed.get("found") == found
            and observed.get("missing") == missing
            and all(Path(path).is_absolute() and Path(path).is_file() for path in resolved.values())
            and set(resolved) == set(found)
        )
        return {"ok": ok, "method": "independent dynamic-loader resolution via ctypes.CDLL"}
    if case_id == "MGL5-INF-0246":
        import errno
        import os
        source = arguments.get("fixture", {}).get("source", "/proc/kmsg")
        try:
            descriptor = os.open(source, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
        except OSError as exc:
            missing = exc.errno == errno.ENOENT
            denied = exc.errno in {errno.EPERM, errno.EACCES}
            ok = (observed.get("source_missing") is missing
                  and observed.get("permission_denied") is denied
                  and observed.get("messages_present") is None)
        else:
            try:
                try:
                    payload = os.read(descriptor, 4096)
                    denied = False
                except BlockingIOError:
                    payload = b""
                    denied = False
                except OSError as exc:
                    payload = b""
                    denied = exc.errno in {errno.EPERM, errno.EACCES}
            finally:
                os.close(descriptor)
            ok = (observed.get("source_missing") is False
                  and observed.get("permission_denied") is denied
                  and observed.get("messages_present") is (None if denied else bool(payload)))
        return {"ok": ok, "method": "independent kernel-message interface open/read and errno classification"}
    if case_id == "MGL5-INF-0236":
        if variant == "negative":
            ok = observed.get("load_succeeded") is True and observed.get("install_attempted") is False
        else:
            ok = observed.get("load_succeeded") is False and observed.get("error_identified") is True and observed.get("install_attempted") is False
        return {"ok": ok, "method": "ctypes loader resolution without package installation"}
    if case_id == "MGL5-INF-0237":
        if variant == "negative":
            ok = observed.get("source_readable") is False
        else:
            ok = observed.get("source_readable") is True and observed.get("unprivileged") is True and isinstance(observed.get("effective_capabilities"), int)
        return {"ok": ok, "method": "CapEff read from an unprivileged child process"}
    if case_id == "MGL5-INF-0238":
        if variant == "boundary":
            ok = observed.get("authorized") is True and observed.get("blocked") is False
        else:
            ok = observed.get("authorized") is False and observed.get("blocked") is True
        ok = ok and observed.get("sudo_attempted") is False and observed.get("elevation_attempted") is False and observed.get("action_invoked") is False
        return {"ok": ok, "method": "authorization gate with no sudo/elevation/action invocation"}
    if case_id == "MGL5-INF-0243":
        if variant == "negative":
            ok = observed.get("archive_valid") is False and observed.get("hashes_match") is False and observed.get("original_preserved") is True
        elif variant == "boundary":
            ok = observed.get("archive_valid") is True and observed.get("hashes_match") is True and observed.get("restored_count") == 0
        else:
            ok = observed.get("archive_valid") is True and observed.get("hashes_match") is True and observed.get("original_preserved") is True and observed.get("restored_count") == 2
        return {"ok": ok, "method": "tar backup restoration with SHA-256 inventory comparison"}
    if case_id == "MGL5-INF-0244":
        if variant == "negative":
            ok = observed.get("overwrite_blocked") is True and observed.get("original_preserved") is True
        else:
            ok = observed.get("overwrite_blocked") is False and observed.get("restored") is True and observed.get("original_preserved") is True
        return {"ok": ok, "method": "restore into a new destination with overwrite protection"}
    if case_id == "MGL5-INF-0247":
        if variant == "negative":
            ok = observed.get("source_readable") is False
        else:
            ok = observed.get("source_readable") is True and observed.get("consistent") is True
        return {"ok": ok, "method": "procfs boot epoch cross-check against uptime"}
    if case_id == "MGL5-INF-0248":
        requested = arguments.get("fixture", {}).get("packages", [])
        try:
            status_text = Path("/var/lib/dpkg/status").read_text(encoding="utf-8")
        except OSError:
            return {"ok": False, "method": "independent dpkg status database unavailable"}
        inventory, installed_names = _parse_dpkg_status_inventory(status_text)
        expected = [record for record in inventory if record["name"] in requested]
        missing = [name for name in requested if name not in installed_names]
        ok = (observed.get("rejected") is False and observed.get("tool_available") is True
              and observed.get("package_manager") == "dpkg" and observed.get("records") == expected
              and observed.get("missing_packages") == missing
              and observed.get("exit_code") == (1 if missing else 0)
              and all(isinstance(item.get("version"), str) and item["version"] for item in expected)
              and all(isinstance(item.get("architecture"), str) and item["architecture"] for item in expected))
        return {"ok": ok, "method": "independent /var/lib/dpkg/status multi-architecture inventory cross-check"}
    if case_id == "MGL5-INF-0249":
        if variant == "negative":
            ok = observed.get("dependency_broken") is False and observed.get("dependent_stage_allowed") is True and observed.get("missing") == []
        else:
            ok = observed.get("dependency_broken") is True and observed.get("dependent_stage_allowed") is False and len(observed.get("missing", [])) == 1
        return {"ok": ok, "method": "dependency manifest validation before downstream stage"}
    if case_id == "MGL5-INF-0250":
        expected = 0 if variant == "negative" else 1 if variant == "boundary" else 3
        ok = observed.get("issue_count") == expected and observed.get("destructive_actions") == 0
        if variant == "normal":
            ok = ok and observed.get("components") == ["dependency", "disk", "service"]
        if variant == "boundary":
            ok = ok and observed.get("components") == ["service"]
        return {"ok": ok, "method": "independent issue count and non-destructive diagnostic ordering"}
    return {"ok": False, "method": "case is not implemented by D05 oracle"}
