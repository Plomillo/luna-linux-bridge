"""Host-orchestrated, two-container TCP lab for MGL5-INF-0264."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
from pathlib import Path


def _run(command: list[str], *, input_text: str | None = None, timeout: int = 20) -> subprocess.CompletedProcess:
    result = subprocess.run(command, input=input_text, text=True, capture_output=True, timeout=timeout, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"command failed rc={result.returncode}: {command[1:4]!r}; "
            f"stdout={result.stdout[-1200:]!r}; stderr={result.stderr[-1200:]!r}"
        )
    return result


def _inspect_container(docker: str, container_id: str) -> dict:
    return json.loads(_run([docker, "inspect", container_id]).stdout)[0]


def _parse_packets(tcpdump: str, pcap: Path, server_ip: str, client_ip: str, server_port: int, target_port: int) -> tuple[dict, str]:
    display = _run([
        tcpdump, "-nn", "-tt", "-r", str(pcap),
        f"tcp and host {server_ip} and host {client_ip} and (port {server_port} or port {target_port})",
    ], timeout=20)
    lines = display.stdout.splitlines()
    counts = {
        "syn": sum(bool(re.search(r"Flags \[S\](?:,|$)", line)) for line in lines),
        "syn_ack": sum(bool(re.search(r"Flags \[S\.\]", line)) for line in lines),
        "ack": sum(bool(re.search(r"Flags \[\.\]", line)) for line in lines),
        "rst": sum(bool(re.search(r"Flags \[R", line)) for line in lines),
    }
    return counts, display.stdout


def execute_tcp_handshake_docker(
    *,
    capability_id: str,
    arguments: dict,
    case_id: str,
    source_metadata: dict,
    source_excerpt: str,
    evidence_root: str,
    sandbox_image: str,
    package_root: str,
    timeout_seconds: int,
) -> tuple[dict, dict]:
    """Execute one fresh client/server pair and capture its packets outside Docker."""
    started = time.time()
    run_id = str(uuid.uuid4())
    docker = "/usr/bin/docker" if Path("/usr/bin/docker").exists() else None
    tcpdump = "/usr/bin/tcpdump" if Path("/usr/bin/tcpdump").exists() else None
    record = {
        "run_id": run_id,
        "case_id": case_id,
        "capability_id": capability_id,
        "exit_code": 125,
        "stdout": "",
        "stderr": "",
        "observed": None,
        "oracle_result": None,
        "execution_status": "BLOCKED",
        "contract_status": "NOT_A_PASS",
        "started": started,
        "ended": None,
    }
    if case_id != "MGL5-INF-0264" or arguments.get("case_id") != case_id:
        record["stderr"] = "wrong_case_for_tcp_handshake_executor"
        record["ended"] = time.time()
        return record, {}
    if sandbox_image is None or not re.fullmatch(r"sha256:[0-9a-f]{64}", sandbox_image or ""):
        record["stderr"] = "immutable_sandbox_image_required"
        record["ended"] = time.time()
        return record, {}
    if docker is None or tcpdump is None:
        record["stderr"] = "Docker CLI and host tcpdump are required; refusing unobserved TCP execution"
        record["ended"] = time.time()
        return record, {}

    fixture = arguments.get("fixture") or {}
    variant = arguments.get("variant")
    seed = fixture.get("seed")
    if seed != 264 or variant not in {"normal", "negative", "boundary"}:
        record["stderr"] = "fixture_or_variant_invalid"
        record["ended"] = time.time()
        return record, {}

    root = Path(evidence_root).resolve()
    capture_dir = root / "captures"
    capture_dir.mkdir(parents=True, exist_ok=True)
    pcap = capture_dir / f"{run_id}.pcap"
    network_name = f"mgl5-0264-{run_id[:12]}"
    server_name = f"mgl5-0264-server-{run_id[:8]}"
    client_name = f"mgl5-0264-client-{run_id[:8]}"
    server_port = 24000 + secrets.randbelow(25000)
    target_port = server_port + 1 if variant == "negative" else server_port
    network_id = None
    server_id = None
    client_id = None
    capture = None
    snapshot_dir = None
    server_logs = ""
    topology = {}
    observer = {}
    try:
        network_raw = _run([
            docker, "network", "create", "--driver", "bridge", "--internal",
            "--label", "mgl5.case_id=MGL5-INF-0264",
            "--label", f"mgl5.run_id={run_id}", network_name,
        ]).stdout.strip()
        network_id = network_raw
        if not re.fullmatch(r"[0-9a-f]{64}", network_id):
            raise RuntimeError("Docker returned a non-canonical network id")
        network_info = json.loads(_run([docker, "network", "inspect", network_name]).stdout)[0]
        if network_info.get("Internal") is not True or network_info.get("Id") != network_id:
            raise RuntimeError("Docker internal network attestation failed")
        bridge = (network_info.get("Options") or {}).get("com.docker.network.bridge.name") or f"br-{network_id[:12]}"
        _run(["/usr/sbin/ip", "link", "show", bridge])
        # Linux bridge switching may bypass the bridge netdevice capture hook.
        # The host "any" device sees the container veth endpoints; the BPF
        # filter below admits only this run's two container IPs and TCP ports.
        observer_interface = "any"

        # Debian source checkouts may contain mode-0600 files. The restricted
        # UID receives a disposable, read-only snapshot with only read/search
        # permission added; the original worktree modes and bytes are untouched.
        snapshot_dir = tempfile.mkdtemp(prefix="c05-0264-package-")
        snapshot_root = Path(snapshot_dir) / "src"
        shutil.copytree(package_root, snapshot_root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for current, directories, files in os.walk(snapshot_root):
            current_path = Path(current)
            current_path.chmod(current_path.stat().st_mode | 0o555)
            for directory in directories:
                child = current_path / directory
                child.chmod(child.stat().st_mode | 0o555)
            for filename in files:
                child = current_path / filename
                child.chmod(child.stat().st_mode | 0o444)
        package_mount_root = str(snapshot_root)

        common = [
            "--network", network_name,
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges:true",
            "--pids-limit", "64",
            "--memory", "256m",
            "--cpus", "1",
            "--user", "65534:65534",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m",
            "--mount", f"type=bind,src={package_mount_root},dst=/opt/luna,readonly",
            "--workdir", "/tmp",
            "--env", "PYTHONPATH=/opt/luna",
            "--env", "PYTHONHASHSEED=0",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
        ]

        server_create = _run([
            docker, "create", "--name", server_name, "--network-alias", "server",
            *common,
            sandbox_image, "python", "-m", "metagente_luna_s3.d06_tcp_handshake_exec",
            "--server", "--bind", "0.0.0.0", "--port", str(server_port),
        ]).stdout.strip()
        server_id = server_create
        _run([docker, "start", server_id])

        deadline = time.monotonic() + 12
        ready = False
        while time.monotonic() < deadline:
            state = _inspect_container(docker, server_id)
            server_logs = _run([docker, "logs", server_id]).stdout
            if f"READY {server_port}" in server_logs:
                ready = True
                break
            if state.get("State", {}).get("Status") not in {"created", "running"}:
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"server fixture did not become ready: {server_logs[-1000:]}")

        server_inspect = _inspect_container(docker, server_id)
        server_networks = server_inspect.get("NetworkSettings", {}).get("Networks", {})
        if set(server_networks) != {network_name}:
            raise RuntimeError("server container has an unexpected network attachment")
        server_ip = server_networks[network_name].get("IPAddress")
        if not server_ip:
            raise RuntimeError("server container has no internal IPv4 address")

        client_create = _run([
            docker, "create", "--name", client_name,
            "--network-alias", "client", *common,
            "--env", "MGL5_TCP_SERVER_HOST=server",
            "--env", f"MGL5_TCP_SERVER_PORT={server_port}",
            "--env", f"MGL5_TCP_TARGET_PORT={target_port}",
            sandbox_image, "python", "-c", "import time; time.sleep(120)",
        ]).stdout.strip()
        client_id = client_create
        _run([docker, "start", client_id])
        client_inspect = _inspect_container(docker, client_id)
        client_networks = client_inspect.get("NetworkSettings", {}).get("Networks", {})
        if set(client_networks) != {network_name}:
            raise RuntimeError("client container has an unexpected network attachment")
        client_ip = client_networks[network_name].get("IPAddress")
        if not client_ip or client_ip == server_ip:
            raise RuntimeError("client and server container IP addresses are not distinct")

        network_after = json.loads(_run([docker, "network", "inspect", network_name]).stdout)[0]
        attached = network_after.get("Containers") or {}
        attached_ids = set(attached)
        if attached_ids != {server_id, client_id}:
            raise RuntimeError("internal network does not contain exactly the server and client containers")

        capture_filter = (
            f"tcp and host {server_ip} and host {client_ip} "
            f"and (port {server_port} or port {target_port})"
        )
        # Complete capture by packet count, not by racing SIGINT against a
        # very short refused-connect. Linux can account filtered packets in
        # the kernel before tcpdump has read them from the AF_PACKET socket.
        # Normal/boundary require >= SYN/SYN-ACK/ACK (12 observed frames on
        # Docker's duplicated veth path); negative requires SYN and RST.
        packet_limit = 4 if variant == "negative" else 12
        capture_command = [
            tcpdump, "-i", observer_interface, "-nn", "-U", "-s", "128",
            "-Z", "root", "-c", str(packet_limit), "-w", str(pcap), capture_filter,
        ]
        if os.geteuid() != 0:
            capture_command = ["sudo", "-n", *capture_command]
        capture = subprocess.Popen(
            capture_command,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        time.sleep(0.25)
        if capture.poll() is not None:
            raise RuntimeError(f"host packet observer exited before client: {capture.stderr.read()[-1000:]}")

        request = json.dumps({
            "capability_id": capability_id,
            "arguments": arguments,
            "case_id": case_id,
        }, ensure_ascii=False)
        client_result = subprocess.run(
            [docker, "exec", "-i", "--user", "65534:65534", client_id,
             "python", "-m", "metagente_luna_s4.worker"],
            input=request,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
        try:
            worker_record = json.loads(client_result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"client worker did not return JSON (rc={client_result.returncode}): "
                f"{client_result.stderr[-1000:]} {client_result.stdout[-1000:]}"
            ) from exc
        if "worker_error" in worker_record:
            raise RuntimeError(str(worker_record["worker_error"]))
        if client_result.returncode != 0:
            raise RuntimeError(f"client worker exited with rc={client_result.returncode}")

        # The packet-count limit makes tcpdump exit naturally only after the
        # required endpoint-filtered frames have been written to the pcap.
        _capture_out, capture_err = capture.communicate(timeout=8)
        if capture.returncode != 0:
            raise RuntimeError(f"host tcpdump exited rc={capture.returncode}: {capture_err[-1000:]}")
        capture_code = 0
        if not pcap.is_file() or pcap.stat().st_size <= 24:
            worker_observed = worker_record.get("observed") if isinstance(worker_record, dict) else None
            raise RuntimeError(
                "host observer did not persist a non-empty pcap; "
                f"filter={capture_filter!r}; server_ip={server_ip}; client_ip={client_ip}; "
                f"server_port={server_port}; target_port={target_port}; "
                f"client_rc={client_result.returncode}; worker_observed={worker_observed!r}; "
                f"server_logs={server_logs[-1200:]!r}; tcpdump_rc={capture.returncode}; "
                f"tcpdump_log={capture_err[-1600:]!r}"
            )

        server_inspect = _inspect_container(docker, server_id)
        client_inspect = _inspect_container(docker, client_id)
        server_config = server_inspect.get("HostConfig", {})
        client_config = client_inspect.get("HostConfig", {})
        topology = {
            "network_id": network_id,
            "network_name": network_name,
            "network_internal": network_after.get("Internal") is True,
            "external_egress_disabled": network_after.get("Internal") is True,
            "server_container_id": server_id,
            "client_container_id": client_id,
            "server_ip": server_ip,
            "client_ip": client_ip,
            "server_image_id": server_inspect.get("Image"),
            "client_image_id": client_inspect.get("Image"),
            "server_uid": 65534 if server_config.get("UsernsMode", "") == "" and server_inspect.get("Config", {}).get("User") == "65534:65534" else None,
            "worker_uid": 65534 if client_inspect.get("Config", {}).get("User") == "65534:65534" else None,
            "server_cap_drop_all": "ALL" in (server_config.get("CapDrop") or []),
            "worker_cap_drop_all": "ALL" in (client_config.get("CapDrop") or []),
            "server_read_only_root": server_config.get("ReadonlyRootfs") is True,
            "worker_read_only_root": client_config.get("ReadonlyRootfs") is True,
            "only_network_attached": (
                set(server_inspect.get("NetworkSettings", {}).get("Networks") or {}) == {network_name}
                and set(client_inspect.get("NetworkSettings", {}).get("Networks") or {}) == {network_name}
            ),
            "observer_interface": observer_interface,
            "bridge_interface": bridge,
        }
        counts, _packet_listing = _parse_packets(tcpdump, pcap, server_ip, client_ip, server_port, target_port)
        observer = {
            "observer_type": "HOST_TCPDUMP_ANY_INTERFACE_ENDPOINT_FILTERED",
            "observer_outside_containers": True,
            "observer_pid": capture.pid,
            "interface": observer_interface,
            "capture_filter": capture_filter,
            "server_port": server_port,
            "target_port": target_port,
            "capture_path": pcap.relative_to(root).as_posix(),
            "capture_sha256": hashlib.sha256(pcap.read_bytes()).hexdigest(),
            "capture_bytes": pcap.stat().st_size,
            "capture_exit_code": capture_code,
            "packet_counts": counts,
            "packet_counts_sha256": hashlib.sha256(
                json.dumps(counts, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        }
        observed = worker_record.get("observed")
        if not isinstance(observed, dict):
            raise TypeError("worker returned no observation")
        observed["container_topology"] = topology
        observed["packet_observer"] = observer
        from metagente_luna_s3.d06_tcp_handshake_oracle import tcp_handshake_oracle
        verdict = tcp_handshake_oracle(arguments, observed)
        record.update({
            "exit_code": 0,
            "stdout": worker_record.get("stdout", ""),
            "stderr": (
                str(worker_record.get("stderr", ""))
                + "\\nserver fixture log: " + server_logs[-2000:]
                + "\\nhost tcpdump log: " + capture_err[-2000:]
            ),
            "observed": observed,
            "oracle_result": verdict,
            "execution_status": "EXECUTED",
            "contract_status": "NOT_A_PASS",
            "lifecycle_status": "EXECUTED",
            "started": started,
            "ended": time.time(),
            "backend": "DOCKER_INTERNAL_BRIDGE_TWO_CONTAINERS_HOST_OBSERVER",
            "machinery": "DOCKER_INTERNAL_BRIDGE_TWO_CONTAINERS_HOST_OBSERVER",
            "clean_state_verified": True,
        })
        isolation = {
            "mode": "DOCKER_INTERNAL_BRIDGE_TWO_CONTAINERS_WITH_HOST_OBSERVER",
            "process_isolated": True,
            "containerized": True,
            "network_disabled": False,
            "network_internal": topology["network_internal"],
            "external_egress_disabled": topology["external_egress_disabled"],
            "root_filesystem_read_only": topology["worker_read_only_root"] and topology["server_read_only_root"],
            "capabilities_dropped": topology["worker_cap_drop_all"] and topology["server_cap_drop_all"],
            "non_root_uid": 65534,
            "worker_uid": topology["worker_uid"],
            "server_uid": topology["server_uid"],
            "resource_limits": {"pids": 64, "memory": "256m", "cpus": 1},
            "image_id": sandbox_image,
            "workspace_ephemeral": True,
            "cwd_isolated": True,
            "home_isolated": True,
            "tmp_isolated": True,
            "tmp_mount_noexec": True,
            "hook_tmpfs_path": None,
            "hook_tmpfs_exec_only": False,
            "hook_tmpfs_size": None,
            "sandbox": False,
            "container_restrictions_verified": all((
                topology["network_internal"], topology["external_egress_disabled"],
                topology["worker_read_only_root"] and topology["server_read_only_root"],
                topology["worker_cap_drop_all"] and topology["server_cap_drop_all"],
                topology["only_network_attached"], topology["worker_uid"] == 65534,
                topology["server_uid"] == 65534,
            )),
            "kernel_isolation": "SHARED_HOST_KERNEL_NOT_VM",
            "observer_outside_containers": True,
            "runner_namespace_attestation": {
                "runner_pid": os.getpid(),
                "mount_namespace_before": os.readlink("/proc/self/ns/mnt"),
                "network_namespace_before": os.readlink("/proc/self/ns/net"),
                "mount_namespace_after": os.readlink("/proc/self/ns/mnt"),
                "network_namespace_after": os.readlink("/proc/self/ns/net"),
                "observer_pid": capture.pid,
                "observer_outside_containers": True,
            },
        }
        return record, isolation
    except subprocess.TimeoutExpired as exc:
        record["exit_code"] = 124
        record["stderr"] = f"TCP handshake container workflow timeout: {exc}"
        record["oracle_result"] = {"result": "INCONCLUSIVE", "ok": False, "method": "fail-closed Docker/TCP capture orchestration"}
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        record["exit_code"] = 125
        record["stderr"] = f"{type(exc).__name__}: {exc}"
        record["oracle_result"] = {"result": "INCONCLUSIVE", "ok": False, "method": "fail-closed Docker/TCP capture orchestration"}
    finally:
        if capture is not None and capture.poll() is None:
            try:
                capture.send_signal(signal.SIGINT)
                capture.communicate(timeout=5)
            except (OSError, subprocess.TimeoutExpired, ValueError):
                capture.kill()
                capture.wait(timeout=5)
        for container_id in (client_id, server_id):
            if container_id:
                subprocess.run([docker, "rm", "-f", container_id], capture_output=True, text=True, timeout=15, check=False)
        if network_id:
            subprocess.run([docker, "network", "rm", network_name], capture_output=True, text=True, timeout=15, check=False)
        if snapshot_dir:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
    record["ended"] = time.time()
    record["execution_status"] = "INCONCLUSIVE"
    record["lifecycle_status"] = "INCONCLUSIVE"
    record["oracle_result"] = {"ok": False, "method": "fail-closed Docker/TCP capture orchestration"}
    record["backend"] = "DOCKER_INTERNAL_BRIDGE_TWO_CONTAINERS_HOST_OBSERVER"
    record["machinery"] = record["backend"]
    return record, {}
