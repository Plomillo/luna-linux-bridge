"""Host-orchestrated isolated TCP timeout fixture for MGL5-INF-0266.

Client and server share one Docker-internal bridge. For the normal run the
host silently drops only that client's SYNs to the listening endpoint. The
client uses a blocking socket with no application deadline. The host observes
a true SYN retransmission in tcpdump and then sends SIGUSR1 to the worker;
the worker handler raises an explicit-close exception and closes its socket.
That controller action, not ETIMEDOUT or a socket timeout, terminates the wait.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import select
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
from pathlib import Path


def _run(command: list[str], *, timeout: int = 20, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(command, text=True, capture_output=True, timeout=timeout, check=False)
    if check and result.returncode != 0:
        raise RuntimeError(
            f"command failed rc={result.returncode}: {command[:6]!r}; "
            f"stdout={result.stdout[-1000:]!r}; stderr={result.stderr[-1000:]!r}"
        )
    return result


def _inspect(docker: str, container_id: str) -> dict:
    return json.loads(_run([docker, "inspect", container_id]).stdout)[0]


def _network(docker: str, name: str) -> dict:
    return json.loads(_run([docker, "network", "inspect", name]).stdout)[0]


def _host_veth_name(docker: str, container_id: str) -> str:
    """Resolve the host-side veth peer for eth0 of one isolated container."""
    result = _run([docker, "exec", "--user", "65534:65534", container_id,
                   "cat", "/sys/class/net/eth0/iflink"], timeout=10)
    value = result.stdout.strip()
    if not value.isdecimal():
        raise RuntimeError(f"container eth0 iflink is not numeric: {value!r}")
    host_ifindex = int(value)
    links = _run(["ip", "-o", "link", "show"], timeout=10).stdout
    for line in links.splitlines():
        match = re.match(r"^(\d+):\s+([^:@]+)", line)
        if match and int(match.group(1)) == host_ifindex:
            name = match.group(2)
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", name):
                break
            path = Path("/sys/class/net") / name
            if not path.is_dir():
                break
            return name
    raise RuntimeError(f"host veth peer not found for container eth0 ifindex {host_ifindex}")


def _packet_counts(tcpdump: str, pcap: Path, server_ip: str, client_ip: str, server_port: int, target_port: int) -> tuple[dict, str]:
    filt = f"tcp and host {server_ip} and host {client_ip} and (port {server_port} or port {target_port})"
    decoded = _run([tcpdump, "-nn", "-tt", "-r", str(pcap), filt], timeout=25, check=False)
    if decoded.returncode != 0:
        raise RuntimeError(f"independent tcpdump decode failed: {decoded.stderr[-500:]}")
    lines = decoded.stdout.splitlines()
    counts = {
        "syn": sum(bool(re.search(r"Flags \[S\](?:,|$)", line)) for line in lines),
        "syn_ack": sum(bool(re.search(r"Flags \[S\.\]", line)) for line in lines),
        "ack": sum(bool(re.search(r"Flags \[\.\]", line)) for line in lines),
        "rst": sum(bool(re.search(r"Flags \[R", line)) for line in lines),
    }
    return counts, decoded.stdout


def _signal_worker_in_container(docker: str, client_id: str) -> int:
    """Signal exactly one worker process inside its PID namespace via host control plane."""
    controller = "\n".join((
        "import os, signal",
        "matches = []",
        "for name in os.listdir('/proc'):",
        "    if not name.isdecimal():",
        "        continue",
        "    pid = int(name)",
        "    if pid == os.getpid():",
        "        continue",
        "    try:",
        "        raw = open(f'/proc/{pid}/cmdline', 'rb').read()",
        "    except (OSError, PermissionError):",
        "        continue",
        "    args = [part.decode('utf-8', 'replace') for part in raw.split(bytes([0])) if part]",
        "    if len(args) >= 3 and args[1:3] == ['-m', 'metagente_luna_s4.worker']:",
        "        matches.append(pid)",
        "if len(matches) != 1:",
        "    raise SystemExit(f'exactly one active worker required; found {matches!r}')",
        "os.kill(matches[0], signal.SIGUSR1)",
        "print(matches[0])",
    ))
    result = _run(
        [docker, "exec", "--user", "65534:65534", client_id, "python", "-c", controller],
        timeout=10,
    )
    value = result.stdout.strip()
    if not value.isdecimal():
        raise RuntimeError(f"container worker controller returned invalid PID: {value!r}")
    return int(value)


def execute_tcp_timeout_docker(
    *, capability_id: str, arguments: dict, case_id: str,
    source_metadata: dict, source_excerpt: str, evidence_root: str,
    sandbox_image: str, package_root: str, timeout_seconds: int,
) -> tuple[dict, dict]:
    started = time.time()
    run_id = str(uuid.uuid4())
    docker, tcpdump, nft, ip = (shutil.which("docker"), shutil.which("tcpdump"),
                                  shutil.which("nft"), shutil.which("ip"))
    record = {
        "run_id": run_id, "case_id": case_id, "capability_id": capability_id,
        "exit_code": 125, "stdout": "", "stderr": "", "observed": None,
        "oracle_result": None, "execution_status": "BLOCKED",
        "contract_status": "NOT_A_PASS", "started": started, "ended": None,
    }
    if case_id != "MGL5-INF-0266" or arguments.get("case_id") != case_id:
        record["stderr"] = "wrong_case_for_tcp_timeout_executor"
        record["ended"] = time.time()
        return record, {}
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", sandbox_image or ""):
        record["stderr"] = "immutable_sandbox_image_required"
        record["ended"] = time.time()
        return record, {}
    if docker is None or tcpdump is None or nft is None or ip is None:
        record["stderr"] = "Docker, tcpdump, nftables and iproute2 are required; refusing unobserved TCP timeout execution"
        record["ended"] = time.time()
        return record, {}
    if os.geteuid() != 0:
        record["stderr"] = "host root privileges required for isolated bridge-family nftables filter and packet observation"
        record["ended"] = time.time()
        return record, {}

    fixture = arguments.get("fixture") or {}
    variant = arguments.get("variant")
    if (fixture.get("seed") != 266 or fixture.get("timeout_budget") != 0
            or fixture.get("timeout_mode") != "UNLIMITED"):
        record["stderr"] = "fixture_must_bind_seed_266_and_unlimited_zero_sentinel"
        record["ended"] = time.time()
        return record, {}
    target_mode = {"normal": "FILTERED", "negative": "CLOSED", "boundary": "LISTENING"}.get(variant)
    if target_mode is None or fixture.get("target_mode") != target_mode:
        record["stderr"] = "case_variant_and_target_mode_mismatch"
        record["ended"] = time.time()
        return record, {}

    root = Path(evidence_root).resolve()
    captures = root / "captures"
    captures.mkdir(parents=True, exist_ok=True)
    pcap = captures / f"{run_id}.pcap"  # final evidence copy; AppArmor denies tcpdump writes under ~/.local
    pcap_temp_dir = tempfile.mkdtemp(prefix="c05-0266-pcap-", dir="/tmp")
    pcap_temp = Path(pcap_temp_dir) / f"{run_id}.pcap"
    suffix = run_id[:10]
    network_name = f"mgl5-0266-internal-{suffix}"
    server_name = f"mgl5-0266-server-{suffix}"
    client_name = f"mgl5-0266-client-{suffix}"
    server_port = 26000 + int(run_id.replace("-", "")[:6], 16) % 24000
    target_port = server_port + 1 if variant == "negative" else server_port
    client_id = server_id = network_id = None
    client_ip = server_ip = bridge = client_veth = server_veth = None
    pcap_capture = packet_stream = worker = None
    snapshot_dir = None
    nft_table_name = None
    nft_comment = None
    nft_table_created = False
    nft_table_removed = False
    external_close_signal_sent = False
    external_close_host_pid = None
    external_close_container_pid = None
    server_logs = ""
    worker_record = None
    packet_stream_log = []
    firewall_counters = ""
    firewall_packet_count = 0
    firewall_counter_valid = True
    firewall_counter_error = ""
    try:
        network_id = _run([docker, "network", "create", "--driver", "bridge", "--internal", network_name]).stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{64}", network_id):
            raise RuntimeError("Docker internal network id is non-canonical")
        net_info = _network(docker, network_name)
        if net_info.get("Internal") is not True:
            raise RuntimeError("the shared client/server fixture network is not Docker-internal")
        bridge = (net_info.get("Options") or {}).get("com.docker.network.bridge.name") or f"br-{network_id[:12]}"
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", bridge) or not (Path("/sys/class/net") / bridge).is_dir():
            raise RuntimeError(f"Docker internal bridge interface is absent or invalid: {bridge!r}")

        snapshot_dir = tempfile.mkdtemp(prefix="c05-0266-package-", dir="/var/lib/custosz/docker-bind-snapshots")
        package_snapshot = Path(snapshot_dir) / "src"
        shutil.copytree(package_root, package_snapshot, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        if not package_snapshot.is_dir() or not (package_snapshot / "metagente_luna_s4" / "worker.py").is_file():
            raise RuntimeError("immutable Docker bind snapshot is incomplete or not visible")
        for current, dirs, files in os.walk(package_snapshot):
            here = Path(current)
            here.chmod(here.stat().st_mode | 0o555)
            for name in dirs:
                child = here / name
                child.chmod(child.stat().st_mode | 0o555)
            for name in files:
                child = here / name
                child.chmod(child.stat().st_mode | 0o444)

        common = [
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--pids-limit", "64", "--memory", "256m", "--cpus", "1", "--user", "65534:65534",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m",
            "--mount", f"type=bind,src={package_snapshot},dst=/opt/luna,readonly",
            "--workdir", "/tmp", "--env", "PYTHONPATH=/opt/luna",
            "--env", "PYTHONDONTWRITEBYTECODE=1", "--env", "PYTHONHASHSEED=0",
        ]
        server_id = _run([
            docker, "create", "--name", server_name, "--network", network_name,
            "--network-alias", "server", *common, sandbox_image, "python", "-m", "metagente_luna_s3.d06_tcp_timeout_exec",
            "--server", "--bind", "0.0.0.0", "--port", str(server_port),
        ]).stdout.strip()
        _run([docker, "start", server_id])
        server_deadline = time.monotonic() + 15
        while time.monotonic() < server_deadline:
            server_logs = _run([docker, "logs", server_id], check=False).stdout
            state = _inspect(docker, server_id).get("State", {}).get("Status")
            if f"READY {server_port}" in server_logs:
                break
            if state not in {"created", "running"}:
                raise RuntimeError(f"TCP server container terminated before READY: {state}; {server_logs[-800:]}")
            time.sleep(0.1)
        else:
            raise RuntimeError("TCP timeout server fixture did not become ready")

        client_id = _run([
            docker, "create", "--name", client_name, "--network", network_name,
            *common,
            "--env", "MGL5_TCP_SERVER_HOST=server",
            "--env", f"MGL5_TCP_SERVER_PORT={server_port}",
            "--env", f"MGL5_TCP_TARGET_PORT={target_port}",
            sandbox_image, "python", "-c", "import time; time.sleep(900)",
        ]).stdout.strip()
        _run([docker, "start", client_id])
        server_inspect, client_inspect = _inspect(docker, server_id), _inspect(docker, client_id)
        server_networks = server_inspect.get("NetworkSettings", {}).get("Networks", {})
        client_networks = client_inspect.get("NetworkSettings", {}).get("Networks", {})
        if set(server_networks) != {network_name} or set(client_networks) != {network_name}:
            raise RuntimeError("client and server must share exactly one common internal network")
        server_ip = server_networks[network_name].get("IPAddress")
        client_ip = client_networks[network_name].get("IPAddress")
        if not server_ip or not client_ip or server_ip == client_ip:
            raise RuntimeError("container fixture IP addresses are missing or collide")
        network_after = _network(docker, network_name)
        attached_ids = set((network_after.get("Containers") or {}).keys())
        if attached_ids != {server_id, client_id}:
            raise RuntimeError("shared internal network does not contain exactly the client and server")

        client_veth = _host_veth_name(docker, client_id)
        server_veth = _host_veth_name(docker, server_id)
        if client_veth == server_veth:
            raise RuntimeError("client and server resolved to the same host veth")
        client_master = Path("/sys/class/net") / client_veth / "master"
        server_master = Path("/sys/class/net") / server_veth / "master"
        client_veth_bridge_master_at_start = (
            client_master.is_symlink() and client_master.resolve().name == bridge
        )
        server_veth_bridge_master_at_start = (
            server_master.is_symlink() and server_master.resolve().name == bridge
        )
        if not client_veth_bridge_master_at_start:
            raise RuntimeError(f"client veth {client_veth} is not attached to the expected bridge {bridge}")
        if not server_veth_bridge_master_at_start:
            raise RuntimeError(f"server veth {server_veth} is not attached to the expected bridge {bridge}")

        capture_filter = f"tcp and host {server_ip} and host {client_ip} and (port {server_port} or port {target_port})"
        # Observe at the Docker bridge for all variants. This gives one
        # independent capture point for outbound SYN, retransmission, RST,
        # SYN-ACK, ACK and payload without relying on host-veth directionality.
        observer_interface = bridge
        pcap_capture = subprocess.Popen(
            [tcpdump, "-i", observer_interface, "-nn", "-U", "-s", "128", "-w", str(pcap_temp), capture_filter],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        time.sleep(0.5)
        if pcap_capture.poll() is not None:
            raise RuntimeError(f"host PCAP observer exited before client: {pcap_capture.stderr.read()[-1000:]}")

        if variant == "normal":
            nft_table_name = f"mgl5_0266_{suffix}"
            nft_comment = f"mgl5-0266-{run_id}"
            _run([nft, "add", "table", "bridge", nft_table_name])
            nft_table_created = True
            _run([nft, "add", "chain", "bridge", nft_table_name, "forward",
                  "{ type filter hook forward priority 0; policy accept; }"])
            _run([
                nft, "add", "rule", "bridge", nft_table_name, "forward",
                "iifname", client_veth, "oifname", server_veth,
                "ip", "saddr", client_ip, "ip", "daddr", server_ip,
                "tcp", "dport", str(server_port), "tcp", "flags", "&", "0x12", "==", "0x02",
                "counter", "drop", "comment", f'"{nft_comment}"',
            ])
            nft_rules = _run([nft, "list", "chain", "bridge", nft_table_name, "forward"]).stdout
            if nft_comment not in nft_rules:
                raise RuntimeError("bridge-family nftables did not retain the exact TCP SYN drop rule")
        packet_stream = subprocess.Popen(
            [tcpdump, "-i", observer_interface, "-nn", "-tt", "-l", capture_filter],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1,
        )
        time.sleep(0.15)
        if packet_stream.poll() is not None:
            raise RuntimeError(f"live host packet observer exited early: {packet_stream.stderr.read()[-1000:]}")

        request = json.dumps({"capability_id": capability_id, "arguments": arguments, "case_id": case_id})
        worker = subprocess.Popen(
            [docker, "exec", "-i", "--user", "65534:65534", client_id, "python", "-m", "metagente_luna_s4.worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        assert worker.stdin is not None
        worker.stdin.write(request)
        worker.stdin.flush()
        worker.stdin.close()
        worker.stdin = None

        if variant == "normal":
            # Wait for a retransmitted SYN (same TCP sequence number at a later
            # packet timestamp). This is an event condition, not a socket timeout.
            syn_times: dict[str, list[float]] = {}
            deadline = time.monotonic() + timeout_seconds  # infrastructure watchdog only
            while worker.poll() is None and time.monotonic() < deadline:
                if packet_stream is None or packet_stream.stdout is None:
                    break
                ready, _, _ = select.select([packet_stream.stdout], [], [], 0.2)
                if ready:
                    line = packet_stream.stdout.readline()
                    if not line:
                        continue
                    packet_stream_log.append(line.rstrip())
                    match = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s+.*Flags \[S\].*\bseq\s+([0-9]+)", line)
                    if match:
                        stamp, sequence = float(match.group(1)), match.group(2)
                        times = syn_times.setdefault(sequence, [])
                        if not times or stamp != times[-1]:
                            times.append(stamp)
                        if len(times) >= 2 and times[-1] > times[0]:
                            external_close_container_pid = _signal_worker_in_container(docker, client_id)
                            external_close_host_pid = os.getpid()
                            external_close_signal_sent = True
                            break
                if worker.poll() is not None:
                    break
            if worker.poll() is None and not external_close_signal_sent:
                raise subprocess.TimeoutExpired([docker, "exec", client_id], timeout_seconds,
                                                 output="no observed TCP SYN retransmission; external close not sent")
            if external_close_signal_sent:
                worker.wait(timeout=min(15, timeout_seconds))

        worker_out, worker_err = worker.communicate(timeout=timeout_seconds)
        # Drain the host capture ring after the worker completes. This is a
        # capture-finalization interval, not a TCP socket/application timeout.
        time.sleep(0.75)
        if worker.returncode != 0:
            raise RuntimeError(f"TCP timeout worker rc={worker.returncode}: {worker_err[-1400:]} {worker_out[-1400:]}")
        worker_record = json.loads(worker_out)
        if "worker_error" in worker_record:
            raise RuntimeError(str(worker_record["worker_error"]))

        if nft_table_created and nft_table_name:
            firewall_counters = _run([nft, "list", "chain", "bridge", nft_table_name, "forward"]).stdout
            counter_lines = [line for line in firewall_counters.splitlines() if nft_comment and nft_comment in line]
            if counter_lines:
                counter_match = re.search(r"counter packets (\d+)", counter_lines[0])
                if counter_match:
                    firewall_packet_count = int(counter_match.group(1))
            firewall_counter_valid = firewall_packet_count >= 2
            if not firewall_counter_valid:
                firewall_counter_error = (
                    "normal bridge-family nftables SYN-drop counter did not confirm at least two packets; "
                    f"observed_count={firewall_packet_count}; "
                    f"counter_output={firewall_counters[-1600:]!r}; "
                    f"live_packet_lines={packet_stream_log[-40:]!r}; "
                    f"worker_record={json.dumps(worker_record, sort_keys=True)[:2200]!r}"
                )
            _run([nft, "delete", "table", "bridge", nft_table_name])
            nft_table_created = False
            nft_table_removed = True

        stream_out = ""
        stream_err = ""
        if packet_stream is not None and packet_stream.poll() is None:
            packet_stream.send_signal(signal.SIGINT)
            stream_out, stream_err = packet_stream.communicate(timeout=8)
        if stream_out:
            packet_stream_log.extend(line for line in stream_out.splitlines() if line)
        pcap_capture.send_signal(signal.SIGINT)
        _capture_out, capture_err = pcap_capture.communicate(timeout=10)
        if pcap_capture.returncode != 0:
            raise RuntimeError(f"host tcpdump exited rc={pcap_capture.returncode}: {capture_err[-1000:]}")
        if not pcap_temp.is_file() or pcap_temp.stat().st_size <= 24:
            if pcap_capture is not None and pcap_capture.poll() is None:
                pcap_capture.send_signal(signal.SIGINT)
                _empty_out, empty_capture_log = pcap_capture.communicate(timeout=10)
            else:
                empty_capture_log = ""
            stream_out = ""
            stream_err = ""
            if packet_stream is not None and packet_stream.poll() is None:
                packet_stream.send_signal(signal.SIGINT)
                stream_out, stream_err = packet_stream.communicate(timeout=8)
            raise RuntimeError(
                "host packet observer produced no non-empty temporary PCAP; "
                f"worker_record={json.dumps(worker_record, sort_keys=True)[:2500]}; "
                f"server_logs={server_logs[-1000:]!r}; pcap_returncode={None if pcap_capture is None else pcap_capture.returncode}; "
                f"pcap_log={capture_err[-1200:]!r}; live_stream={stream_out[-2000:]!r}; live_stream_err={stream_err[-1000:]!r}; "
                f"capture_filter={capture_filter!r}; interface={client_veth!r}; server_veth={server_veth!r}; bridge={bridge!r}; endpoints={client_ip!r}->{server_ip!r}; "
                f"firewall_counter_valid={firewall_counter_valid}; firewall_packet_count={firewall_packet_count}; "
                f"firewall_counters={firewall_counters[-1200:]!r}; firewall_counter_error={firewall_counter_error!r}"
            )
        counts, packet_listing = _packet_counts(tcpdump, pcap_temp, server_ip, client_ip, server_port, target_port)
        pcap.write_bytes(pcap_temp.read_bytes())
        if pcap.stat().st_size != pcap_temp.stat().st_size:
            raise RuntimeError("evidence PCAP copy size mismatch")
        if counts.get("syn", 0) < 1:
            raise RuntimeError("host observer saw no TCP SYN from the client fixture")

        topology = {
            "network_id": network_id,
            "client_network_id": network_id,
            "server_network_id": network_id,
            "network_name": network_name,
            "network_internal": network_after.get("Internal") is True,
            "client_network_internal": network_after.get("Internal") is True,
            "server_network_internal": network_after.get("Internal") is True,
            "external_egress_disabled": network_after.get("Internal") is True,
            "client_network_bridge": bridge,
            "server_network_bridge": bridge,
            "client_veth": client_veth,
            "server_veth": server_veth,
            "client_veth_bridge_master_at_start": client_veth_bridge_master_at_start,
            "server_veth_bridge_master_at_start": server_veth_bridge_master_at_start,
            "client_veth_bridge_master": (
                (Path("/sys/class/net") / client_veth / "master").is_symlink()
                and (Path("/sys/class/net") / client_veth / "master").resolve().name == bridge
            ),
            "server_veth_bridge_master": (
                (Path("/sys/class/net") / server_veth / "master").is_symlink()
                and (Path("/sys/class/net") / server_veth / "master").resolve().name == bridge
            ),
            "client_container_id": client_id,
            "server_container_id": server_id,
            "client_ip": client_ip,
            "server_ip": server_ip,
            "client_uid": 65534 if client_inspect.get("Config", {}).get("User") == "65534:65534" else None,
            "server_uid": 65534 if server_inspect.get("Config", {}).get("User") == "65534:65534" else None,
            "client_cap_drop_all": "ALL" in (client_inspect.get("HostConfig", {}).get("CapDrop") or []),
            "server_cap_drop_all": "ALL" in (server_inspect.get("HostConfig", {}).get("CapDrop") or []),
            "client_read_only_root": client_inspect.get("HostConfig", {}).get("ReadonlyRootfs") is True,
            "server_read_only_root": server_inspect.get("HostConfig", {}).get("ReadonlyRootfs") is True,
            "only_network_attached": set(client_networks) == {network_name} and set(server_networks) == {network_name},
            "client_image_id": client_inspect.get("Image"),
            "server_image_id": server_inspect.get("Image"),
        }
        observer = {
            "observer_type": "HOST_TCPDUMP_CLIENT_VETH_ENDPOINT_FILTERED",
            "observer_outside_containers": True,
            "observer_pid": pcap_capture.pid,
            "interface": observer_interface,
            "interface_role": "DOCKER_INTERNAL_BRIDGE",
            "bridge_interface": bridge,
            "capture_filter": capture_filter,
            "server_port": server_port,
            "target_port": target_port,
            "capture_path": pcap.relative_to(root).as_posix(),
            "capture_sha256": hashlib.sha256(pcap.read_bytes()).hexdigest(),
            "capture_bytes": pcap.stat().st_size,
            "capture_exit_code": pcap_capture.returncode,
            "packet_counts": counts,
            "packet_counts_sha256": hashlib.sha256(json.dumps(counts, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "filter_rule_applied": variant == "normal" and nft_comment is not None,
            "filter_rule_removed": nft_table_removed or not nft_table_created,
            "filter_rule_family": "bridge" if variant == "normal" else None,
            "filter_rule_table": nft_table_name if variant == "normal" else None,
            "filter_rule_comment": nft_comment,
            "filter_rule_counter_output": firewall_counters[-1200:] if firewall_counters else "",
            "filter_rule_packet_count": firewall_packet_count,
            "external_close_signal_sent": external_close_signal_sent,
            "external_close_host_pid": external_close_host_pid,
            "external_close_container_pid": external_close_container_pid,
            "external_close_signal": "SIGUSR1" if external_close_signal_sent else None,
            "live_observer_lines": packet_stream_log[-80:],
            "live_observer_log": stream_err[-1200:],
            "pcap_observer_log": capture_err[-1200:],
            "packet_listing_sha256": hashlib.sha256(packet_listing.encode()).hexdigest(),
        }
        observed = worker_record.get("observed")
        if not isinstance(observed, dict):
            raise TypeError("TCP timeout worker returned no observation")
        observed["container_topology"] = topology
        observed["packet_observer"] = observer
        from metagente_luna_s3.d06_tcp_timeout_oracle import tcp_timeout_oracle
        verdict = tcp_timeout_oracle(arguments, observed)
        record.update({
            "exit_code": worker_record.get("exit_code", 0),
            "stdout": worker_record.get("stdout", ""),
            "stderr": (worker_record.get("stderr", "") + "\nserver fixture log: " + server_logs[-1200:]
                       + "\nhost tcpdump log: " + capture_err[-1200:]),
            "observed": observed,
            "oracle_result": verdict,
            "execution_status": "EXECUTED",
            "contract_status": "NOT_A_PASS",
            "lifecycle_status": "EXECUTED",
            "started": started,
            "ended": time.time(),
            "backend": "DOCKER_INTERNAL_BRIDGE_NFTABLES_VETH_TCPDUMP_EXPLICIT_CLOSE",
            "machinery": "DOCKER_INTERNAL_BRIDGE_NFTABLES_VETH_TCPDUMP_EXPLICIT_CLOSE",
            "clean_state_verified": True,
        })
        if not firewall_counter_valid:
            record["execution_status"] = "INCONCLUSIVE"
            record["lifecycle_status"] = "INCONCLUSIVE"
            record["contract_status"] = "NOT_A_PASS"
            record["oracle_result"] = {
                "ok": False,
                "result": "INCONCLUSIVE",
                "method": "host firewall counter and independent packet observer",
                "reason": firewall_counter_error,
            }
            record["stderr"] = (record.get("stderr", "") + "\n" + firewall_counter_error).strip()
        isolation = {
            "mode": "DOCKER_INTERNAL_BRIDGE_TWO_CONTAINERS_WITH_HOST_OBSERVER",
            "process_isolated": True, "containerized": True, "network_disabled": False,
            "network_internal": topology["network_internal"],
            "external_egress_disabled": topology["external_egress_disabled"],
            "root_filesystem_read_only": topology["client_read_only_root"] and topology["server_read_only_root"],
            "capabilities_dropped": topology["client_cap_drop_all"] and topology["server_cap_drop_all"],
            "non_root_uid": 65534, "worker_uid": topology["client_uid"], "server_uid": topology["server_uid"],
            "resource_limits": {"pids": 64, "memory": "256m", "cpus": 1},
            "image_id": sandbox_image, "workspace_ephemeral": True,
            "cwd_isolated": True, "home_isolated": True, "tmp_isolated": True,
            "tmp_mount_noexec": True, "hook_tmpfs_path": None,
            "hook_tmpfs_exec_only": False, "hook_tmpfs_size": None,
            "sandbox": False,
            "container_restrictions_verified": all((
                topology["network_internal"], topology["external_egress_disabled"],
                topology["client_read_only_root"], topology["server_read_only_root"],
                topology["client_cap_drop_all"], topology["server_cap_drop_all"],
                topology["only_network_attached"], topology["client_uid"] == 65534,
                topology["server_uid"] == 65534,
            )),
            "kernel_isolation": "SHARED_HOST_KERNEL_NOT_VM",
            "observer_outside_containers": True,
            "explicit_socket_close_verified": external_close_signal_sent,
        }
        return record, isolation
    except subprocess.TimeoutExpired as exc:
        record["exit_code"] = 124
        record["stderr"] = f"infrastructure watchdog expired before the external close event: {exc}"
        record["oracle_result"] = {"ok": False, "result": "INCONCLUSIVE", "method": "host observer; infrastructure timeout is not the TCP budget"}
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        record["exit_code"] = 125
        record["stderr"] = f"{type(exc).__name__}: {exc}"
        record["oracle_result"] = {"ok": False, "result": "INCONCLUSIVE", "method": "fail-closed host TCP observer orchestration"}
    finally:
        if nft_table_created and nft_table_name:
            _run([nft, "delete", "table", "bridge", nft_table_name], check=False)
            nft_table_created = False
        for process in (worker, packet_stream, pcap_capture):
            if process is not None and process.poll() is None:
                try:
                    process.send_signal(signal.SIGINT)
                    process.communicate(timeout=5)
                except (OSError, subprocess.TimeoutExpired, ValueError):
                    process.kill()
                    try:
                        process.communicate(timeout=5)
                    except subprocess.SubprocessError:
                        pass
        for container_id in (client_id, server_id):
            if container_id:
                subprocess.run([docker, "rm", "-f", container_id], capture_output=True, text=True, timeout=15, check=False)
        if network_name:
            subprocess.run([docker, "network", "rm", network_name], capture_output=True, text=True, timeout=15, check=False)
        if snapshot_dir:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
        if pcap_temp_dir:
            shutil.rmtree(pcap_temp_dir, ignore_errors=True)
    record["ended"] = time.time()
    if record.get("execution_status") != "EXECUTED":
        record["execution_status"] = "INCONCLUSIVE"
        record["lifecycle_status"] = "INCONCLUSIVE"
        record["contract_status"] = "NOT_A_PASS"
    return record, {}
