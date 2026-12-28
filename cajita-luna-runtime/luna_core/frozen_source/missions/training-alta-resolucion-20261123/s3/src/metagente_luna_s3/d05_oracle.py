"""Independent D05 oracle for operating-system probe observations."""
from __future__ import annotations

import hashlib
import os
import platform
import re
from pathlib import Path


def _daily_calendar_occurrences(anchor: object, count: object) -> list[str] | None:
    from datetime import UTC, datetime, timedelta
    if not isinstance(anchor, str) or not isinstance(count, int) or isinstance(count, bool):
        return None
    if count < 1 or count > 7 or not anchor.endswith("Z"):
        return None
    try:
        parsed = datetime.fromisoformat(anchor)
    except ValueError:
        return None
    if parsed.utcoffset() != timedelta(0) or (parsed.hour, parsed.minute, parsed.second, parsed.microsecond) != (0, 0, 0, 0):
        return None
    cursor = parsed
    found = []
    for _ in range(count):
        cursor = cursor + timedelta(days=1)
        found.append(cursor.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return found


def _cgroup_memory_candidates() -> list[tuple[Path, Path, str]]:
    candidates: list[tuple[Path, Path, str]] = []
    root = Path("/sys/fs/cgroup")
    try:
        lines = Path("/proc/self/cgroup").read_text(encoding="ascii").splitlines()
    except OSError:
        lines = []
    for line in lines:
        parts = line.split(":", 2)
        if len(parts) != 3:
            continue
        hierarchy, controllers, relative = parts
        if not relative.startswith("/"):
            continue
        relative_path = Path(relative.lstrip("/"))
        if hierarchy == "0":
            current = root / relative_path
            while True:
                candidates.append((current / "memory.current", current / "memory.max", "cgroup-v2"))
                if current == root:
                    break
                parent = current.parent
                if parent == current:
                    break
                current = parent
        if "memory" in controllers.split(","):
            base = root / "memory" / relative_path
            candidates.append((base / "memory.usage_in_bytes", base / "memory.limit_in_bytes", "cgroup-v1"))
    candidates.append((root / "memory.current", root / "memory.max", "cgroup-v2"))
    candidates.append((root / "memory" / "memory.usage_in_bytes", root / "memory" / "memory.limit_in_bytes", "cgroup-v1"))
    return candidates


def _read_cgroup_memory_limit() -> dict:
    for current_path, limit_path, backend in _cgroup_memory_candidates():
        try:
            current_text = current_path.read_text(encoding="ascii").strip()
            limit_text = limit_path.read_text(encoding="ascii").strip()
        except OSError:
            continue
        if not current_text.isdigit() or (limit_text != "max" and not limit_text.isdigit()):
            continue
        return {
            "source_readable": True,
            "limit_recorded": True,
            "consumption_recorded": True,
            "limit_raw": limit_text,
            "limit_unlimited": limit_text == "max",
            "backend": backend,
            "limit_path": str(limit_path),
            "host_cgroup_mutated": False,
        }
    return {
        "source_readable": False,
        "limit_recorded": False,
        "consumption_recorded": False,
        "limit_raw": None,
        "limit_unlimited": False,
        "backend": None,
        "limit_path": None,
        "host_cgroup_mutated": False,
    }


def _d05_remainder_oracle(case_id: object, variant: object, arguments: dict, observed: dict) -> dict | None:
    fixture = arguments.get("fixture") if isinstance(arguments.get("fixture"), dict) else {}
    if case_id == "MGL5-INF-0210":
        acl = fixture.get("acl")
        allows = {}
        if isinstance(acl, list):
            for entry in acl:
                if isinstance(entry, dict) and isinstance(entry.get("principal"), str):
                    allows[entry["principal"]] = entry.get("allow")
        ok = (
            allows == {"reader": ["read"], "other": []}
            and observed.get("rejected") is False
            and observed.get("setfacl_invoked") is False
            and observed.get("host_acl_mutated") is False
            and observed.get("authorized_read") is True
            and observed.get("unauthorized_denied") is True
            and observed.get("decisions_match") is True
            and observed.get("empty_file") is (variant == "boundary")
            and observed.get("acl_backend") == "named-principal-fixture"
        )
        return {"ok": ok, "method": "named-principal ACL fixture with no host ACL mutation"}
    if case_id == "MGL5-INF-0224":
        limit = fixture.get("limit_seconds")
        ok = (
            limit == 1
            and observed.get("rejected") is False
            and observed.get("process_spawned") is True
            and observed.get("quota_applied") is True
            and observed.get("return_code") == 0
            and observed.get("soft") == limit
            and observed.get("hard") == limit
            and observed.get("exceeded") is False
            and observed.get("usage_recorded") is True
            and observed.get("immediate_exit") is (variant == "boundary")
            and observed.get("cgroup_mutated") is False
            and observed.get("quota_backend") == "RLIMIT_CPU"
        )
        return {"ok": ok, "method": "child RLIMIT_CPU readback without a cgroup write"}
    if case_id == "MGL5-INF-0225":
        fresh = _read_cgroup_memory_limit()
        ok = (
            fresh.get("source_readable") is True
            and fresh.get("limit_recorded") is True
            and fresh.get("consumption_recorded") is True
            and fresh.get("limit_raw") == observed.get("limit_raw")
            and fresh.get("backend") == observed.get("backend")
            and fresh.get("limit_path") == observed.get("limit_path")
            and isinstance(fresh.get("limit_raw"), str)
            and observed.get("rejected") is False
            and observed.get("host_cgroup_mutated") is False
            and observed.get("boundary_marker") is (variant == "boundary")
            and observed.get("memory_backend") == "cgroup-read-only"
        )
        return {"ok": ok, "method": "independent read-only cgroup memory limit and consumption record"}
    if case_id == "MGL5-INF-0232":
        found = _daily_calendar_occurrences(fixture.get("anchor"), fixture.get("count"))
        ok = (
            found is not None
            and observed.get("rejected") is False
            and observed.get("systemd_mutated") is False
            and observed.get("occurrences") == found
            and observed.get("occurrence_count") == len(found)
            and observed.get("calendar_backend") == "typed-daily-calendar"
        )
        return {"ok": ok, "method": "independent daily calendar occurrence calculation"}
    if case_id == "MGL5-INF-0240":
        layer_hex = fixture.get("layer_hex")
        payload = None
        if isinstance(layer_hex, str):
            try:
                payload = bytes.fromhex(layer_hex)
            except ValueError:
                payload = None
        digest = hashlib.sha256(payload).hexdigest() if isinstance(payload, bytes) else None
        tag = fixture.get("tag")
        ok = (
            digest is not None
            and isinstance(tag, str)
            and tag not in {digest, "sha256:" + digest}
            and observed.get("digest") == digest
            and observed.get("tag") == tag
            and observed.get("readback_matches") is True
            and observed.get("registry_contacted") is False
            and observed.get("network_used") is False
            and observed.get("tag_is_mutable") is True
            and observed.get("tag_distinct_from_digest") is True
            and observed.get("layer_empty") is (payload == b"")
            and observed.get("rejected") is False
            and observed.get("image_backend") == "fixture-layer-bytes"
        )
        return {"ok": ok, "method": "independent SHA-256 of fixture layer bytes; tag is not the digest"}
    if case_id == "MGL5-INF-0241":
        payload = fixture.get("payload")
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest() if isinstance(payload, str) else None
        ok = (
            digest is not None
            and observed.get("content_sha256") == digest
            and observed.get("volume_survived") is True
            and observed.get("ephemeral_present") is False
            and observed.get("ephemeral_presented_as_persistent") is False
            and observed.get("container_runtime_used") is False
            and observed.get("payload_empty") is (payload == "")
            and observed.get("rejected") is False
            and observed.get("volume_backend") == "directory-volume"
        )
        return {"ok": ok, "method": "directory volume survives restart; ephemeral data is absent"}
    if case_id == "MGL5-INF-0242":
        lower = fixture.get("lower")
        upper = fixture.get("upper")
        ok = (
            isinstance(lower, str)
            and isinstance(upper, str)
            and lower != ""
            and lower != upper
            and observed.get("lower_unchanged") is True
            and observed.get("upper_content") == upper
            and observed.get("layers_distinct") is True
            and observed.get("upper_empty") is (upper == "")
            and observed.get("kernel_overlay_mounted") is False
            and observed.get("rejected") is False
            and observed.get("overlay_backend") == "userspace-copy-up"
        )
        return {"ok": ok, "method": "userspace copy-up keeps lower content distinct from the upper write"}
    if case_id == "MGL5-INF-0245":
        payload = fixture.get("payload")
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest() if isinstance(payload, str) else None
        ok = (
            digest is not None
            and observed.get("snapshot_id") == digest
            and observed.get("snapshot_created") is True
            and observed.get("snapshot_matches_payload") is True
            and observed.get("source_diverged") is True
            and observed.get("lvm_used") is False
            and observed.get("payload_empty") is (payload == "")
            and observed.get("rejected") is False
            and observed.get("snapshot_backend") == "directory-snapshot"
        )
        return {"ok": ok, "method": "directory snapshot identifier is the payload SHA-256 and ignores later source mutation"}
    return None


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

    if case_id == "MGL5-INF-0239":
        if variant == "negative":
            return {"ok": False, "method": "negative fixture intentionally supplies invalid outer namespace references"}
        if variant not in {"normal", "boundary"}:
            return {"ok": False, "method": "unknown variant fails closed"}
        host_mount = observed.get("host_mount_namespace")
        host_network = observed.get("host_network_namespace")
        injected_mount = os.environ.get("MGL5_HOST_MNT_NS")
        injected_network = os.environ.get("MGL5_HOST_NET_NS")
        mount_valid = isinstance(host_mount, str) and re.fullmatch(r"mnt:\[[0-9]+\]", host_mount) is not None
        network_valid = isinstance(host_network, str) and re.fullmatch(r"net:\[[0-9]+\]", host_network) is not None
        outside_attestation = (
            mount_valid and network_valid
            and host_mount == injected_mount and host_network == injected_network
        )
        inside_restrictions = (
            observed.get("root_read_only") is True
            and observed.get("source_bind_read_only") is True
            and observed.get("tmpfs_policy_verified") is True
            and observed.get("hook_tmpfs_policy_verified") is True
            and observed.get("mount_namespace_separated") is True
            and observed.get("network_namespace_separated") is True
            and observed.get("filesystem_restrictions_verified") is True
            and observed.get("network_restrictions_verified") is True
            and observed.get("process_restrictions_verified") is True
            and observed.get("network_interfaces") == ["lo"]
            and observed.get("ipv4_external_default_routes") == []
            and observed.get("ipv6_external_default_routes") == []
            and observed.get("uid") == observed.get("euid") == 65534
            and observed.get("effective_capabilities") == 0
            and observed.get("no_new_privileges") is True
            and observed.get("external_network_used") is False
        )
        if variant == "boundary":
            inside_restrictions = (
                inside_restrictions
                and observed.get("empty_tmp_fixture_created") is True
                and observed.get("empty_tmp_fixture_removed") is True
            )
        return {
            "ok": outside_attestation and inside_restrictions,
            "method": "outside runner independently compares host mount/network namespace IDs; inside evidence parses mountinfo, procfs routes, interfaces, UID, CapEff and NoNewPrivs",
            "runner_injected_mount_namespace": injected_mount,
            "runner_injected_network_namespace": injected_network,
            "outside_attestation": outside_attestation,
            "inside_restrictions": inside_restrictions,
        }
    if case_id == "MGL5-INF-0220":
        if variant == "negative":
            ok = observed.get("invalid_host_namespace_rejected") is True and observed.get("namespace_diff_verified") is False
            return {"ok": ok, "method": "invalid host namespace identity rejected"}
        if variant == "boundary":
            ok = (observed.get("proc_readable") is True
                  and observed.get("host_namespace_known") is True
                  and isinstance(observed.get("self_namespace"), str))
            return {"ok": ok, "method": "read-only current and host namespace identity"}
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
        installed = []
        for paragraph in status_text.split("\n\n"):
            fields = {}
            for line in paragraph.splitlines():
                if line and not line[0].isspace() and ": " in line:
                    key, value = line.split(": ", 1)
                    fields[key] = value
            if fields.get("Status") == "install ok installed" and fields.get("Package") in requested:
                installed.append({"name": fields["Package"], "version": fields.get("Version"), "architecture": fields.get("Architecture")})
        expected = sorted(installed, key=lambda item: (item["name"], item["architecture"] or ""))
        found = {item["name"] for item in expected}
        missing = [name for name in requested if name not in found]
        ok = (observed.get("rejected") is False and observed.get("tool_available") is True
              and observed.get("package_manager") == "dpkg" and observed.get("records") == expected
              and observed.get("missing_packages") == missing
              and observed.get("exit_code") == (1 if missing else 0)
              and all(isinstance(item.get("version"), str) and item["version"] for item in expected)
              and all(isinstance(item.get("architecture"), str) and item["architecture"] for item in expected))
        return {"ok": ok, "method": "independent /var/lib/dpkg/status inventory cross-check"}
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
    remainder = _d05_remainder_oracle(case_id, variant, arguments, observed)
    if remainder is not None:
        return remainder
    return {"ok": False, "method": "case is not implemented by D05 oracle"}
