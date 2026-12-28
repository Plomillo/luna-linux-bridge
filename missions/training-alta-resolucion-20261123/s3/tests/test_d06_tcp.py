from metagente_luna_s3.d06_tcp_oracle import tcp_refused_oracle
from metagente_luna_s4 import controls
from metagente_luna_s4.d06_tcp_batch import CASES
from metagente_luna_s4.independent_validator import _independent_control_accepts
from metagente_luna_s4.runner import execute


def test_tcp_refused_three_stable_loopback_runs():
    matching = [item for item in CASES if item["case_id"] == "MGL5-INF-0265"]
    assert len(matching) == 1
    spec = matching[0]
    snapshots = []
    for _ in range(3):
        result = execute(spec["capability_id"], spec["arguments"], spec["case_id"])
        assert result["result_status"] == "PASS", result
        assert result["oracle_result"]["ok"] is True
        assert result["observed"]["connect_error"] == "ECONNREFUSED"
        assert result["observed"]["loopback_only"] is True
        snapshots.append({k: result["observed"][k] for k in ("connected","connect_error","loopback_only","external_network_used","target")})
    assert snapshots[0] == snapshots[1] == snapshots[2]

def test_tcp_refused_negative_and_boundary_controls_are_independently_adjudicated():
    controls._build()
    for kind in ("negative", "boundary"):
        item = controls.CONTROLS["MGL5-INF-0265"][kind]
        result = execute(item["capability_id"], item["arguments"], "MGL5-INF-0265", run_kind=kind.upper(),
            control_metadata={"definition": f"{kind} TCP refusal control", "expected_behavior": item["expect"], "source": f"d06_tcp_batch.py:INF-0265:{kind}"})
        assert result["lifecycle_status"] == "EXECUTED"
        assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"])
        assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"])

def test_tcp_oracle_rejects_non_loopback_and_identity_forgery():
    from metagente_luna_s3.d06_tcp_exec import tcp_refused_probe
    args = {"case_id":"MGL5-INF-0265","variant":"normal","fixture":{"timeout_seconds":0.2}}
    observed = tcp_refused_probe(**args)
    assert tcp_refused_oracle(args, observed)["ok"] is True
    assert tcp_refused_oracle(args, {**observed,"target":"198.51.100.1"})["ok"] is False
    assert tcp_refused_oracle(args, {**observed,"case_id":"MGL5-INF-0266"})["ok"] is False


def test_tcp_handshake_registry_and_controls_are_distinct_from_0265():
    from metagente_luna_s3.registry import EXECUTORS, ORACLES, REGISTRY

    controls._build()
    assert REGISTRY["d06_tcp_handshake"].status == "TESTED"
    assert EXECUTORS["d06_tcp_handshake"].__module__.endswith("d06_tcp_handshake_exec")
    assert ORACLES["d06_tcp_handshake_independent"].__module__.endswith("d06_tcp_handshake_oracle")
    assert REGISTRY["d06_tcp_refused"].input_schema["properties"]["case_id"]["const"] == "MGL5-INF-0265"
    assert set(controls.CONTROLS["MGL5-INF-0264"]) == {"negative", "boundary"}


def test_tcp_handshake_executor_rejects_wrong_seed_or_variant():
    from metagente_luna_s3.d06_tcp_handshake_exec import tcp_handshake_probe

    wrong_seed = tcp_handshake_probe(
        case_id="MGL5-INF-0264", variant="normal",
        fixture={"seed": 265, "timeout_seconds": 1.0},
    )
    wrong_variant = tcp_handshake_probe(
        case_id="MGL5-INF-0264", variant="unexpected",
        fixture={"seed": 264, "timeout_seconds": 1.0},
    )
    assert wrong_seed["rejected"] is True
    assert wrong_variant["rejected"] is True


def test_tcp_handshake_oracle_rejects_invalid_observer_attestation():
    from metagente_luna_s3.d06_tcp_handshake_oracle import tcp_handshake_oracle

    args = {
        "case_id": "MGL5-INF-0264", "variant": "normal",
        "fixture": {"seed": 264, "timeout_seconds": 3.0},
    }
    forged = {
        "case_id": "MGL5-INF-0264", "variant": "normal", "seed": 264,
        "connected": True, "connection_completed": True, "payload_echoed": True,
        "connect_error": None, "external_network_used": False,
        "container_topology": {
            "network_id": "a" * 64, "network_internal": True,
            "external_egress_disabled": True, "worker_cap_drop_all": True,
            "server_cap_drop_all": True, "worker_read_only_root": True,
            "server_read_only_root": True, "worker_uid": 65534, "server_uid": 65534,
            "only_network_attached": True, "server_container_id": "server123456",
            "client_container_id": "client123456", "server_ip": "172.29.0.2",
            "client_ip": "172.29.0.3",
        },
        "packet_observer": {
            "observer_type": "HOST_TCPDUMP_ANY_INTERFACE_ENDPOINT_FILTERED",
            "observer_outside_containers": False, "capture_exit_code": 0,
            "observer_pid": 1234, "interface": "any",
            "capture_filter": "tcp and host 172.29.0.2 and host 172.29.0.3",
            "capture_path": "captures/fake.pcap",
            "capture_sha256": "b" * 64, "capture_bytes": 128,
            "packet_counts": {"syn": 1, "syn_ack": 1, "ack": 2, "rst": 0},
        },
    }
    assert tcp_handshake_oracle(args, forged)["ok"] is False


def test_tcp_handshake_independent_verifier_rejects_forged_pcap(tmp_path):
    import hashlib

    from metagente_luna_s4.independent_validator import (
        _independent_tcp_handshake_capture_valid,
    )

    evidence = tmp_path
    captures = evidence / "captures"
    captures.mkdir()
    run_id = "12345678-1234-4234-8234-123456789012"
    payload = b"not a pcap file; forged packet counts are not evidence"
    (captures / f"{run_id}.pcap").write_bytes(payload)
    server_ip, client_ip = "172.29.0.2", "172.29.0.3"
    server_port = target_port = 26400
    value = {
        "case_id": "MGL5-INF-0264", "variant": "normal",
        "container_topology": {
            "network_id": "a" * 64, "network_internal": True,
            "external_egress_disabled": True, "worker_cap_drop_all": True,
            "server_cap_drop_all": True, "worker_read_only_root": True,
            "server_read_only_root": True, "worker_uid": 65534, "server_uid": 65534,
            "only_network_attached": True, "server_container_id": "server123456",
            "client_container_id": "client123456", "server_ip": server_ip,
            "client_ip": client_ip, "server_image_id": "sha256:" + "c" * 64,
            "client_image_id": "sha256:" + "c" * 64,
        },
        "packet_observer": {
            "observer_type": "HOST_TCPDUMP_ANY_INTERFACE_ENDPOINT_FILTERED",
            "observer_outside_containers": True, "capture_exit_code": 0,
            "observer_pid": 1234, "interface": "any",
            "server_port": server_port, "target_port": target_port,
            "capture_filter": f"tcp and host {server_ip} and host {client_ip} and (port {server_port} or port {target_port})",
            "capture_path": f"captures/{run_id}.pcap",
            "capture_sha256": hashlib.sha256(payload).hexdigest(),
            "capture_bytes": len(payload),
            "packet_counts_sha256": hashlib.sha256(b'{"ack":2,"rst":0,"syn":1,"syn_ack":1}').hexdigest(),
            "packet_counts": {"syn": 1, "syn_ack": 1, "ack": 2, "rst": 0},
        },
    }
    ok, reason = _independent_tcp_handshake_capture_valid(
        value, evidence, run_id, "sha256:" + "c" * 64,
    )
    assert ok is False
    assert reason == "independent-pcap-decode-failed"


def _tcp_timeout_observation(variant):
    from metagente_luna_s3.d06_tcp_timeout_oracle import CASE_ID
    counts = {
        "normal": {"syn": 6, "syn_ack": 0, "ack": 0, "rst": 0},
        "negative": {"syn": 1, "syn_ack": 0, "ack": 0, "rst": 1},
        "boundary": {"syn": 1, "syn_ack": 1, "ack": 1, "rst": 0},
    }[variant]
    import hashlib
    return {
        "case_id": CASE_ID,
        "variant": variant,
        "seed": 266,
        "timeout_budget": 0,
        "timeout_mode": "UNLIMITED",
        "application_timeout_applied": False,
        "socket_timeout_seconds": None,
        "socket_blocking": True,
        "application_deadline": None,
        "connected": variant == "boundary",
        "connection_completed": variant == "boundary",
        "connect_error": "ConnectionRefusedError" if variant == "negative" else None,
        "connect_errno": 111 if variant == "negative" else None,
        "kernel_tcp_timeout": False,
        "connection_refused": variant == "negative",
        "explicit_close_requested": variant == "normal",
        "socket_close_reason": "EXPLICIT_EXTERNAL_CONTROLLER_SIGUSR1" if variant == "normal" else None,
        "payload_echoed": variant == "boundary",
        "external_network_used": False,
        "server_host": "server",
        "server_port": 26600,
        "target_port": 26601 if variant == "negative" else 26600,
        "container_topology": {
            "network_id": "a" * 64,
            "client_network_id": "a" * 64, "server_network_id": "a" * 64,
            "network_internal": True,
            "client_network_internal": True, "server_network_internal": True,
            "client_network_bridge": "br-c05-0266", "server_network_bridge": "br-c05-0266",
            "client_veth": "veth-client", "server_veth": "veth-server",
            "client_veth_bridge_master_at_start": True,
            "server_veth_bridge_master_at_start": True,
            "client_veth_bridge_master": True, "server_veth_bridge_master": True,
            "external_egress_disabled": True, "only_network_attached": True,
            "client_uid": 65534, "server_uid": 65534,
            "client_cap_drop_all": True, "server_cap_drop_all": True,
            "client_read_only_root": True, "server_read_only_root": True,
            "client_container_id": "c" * 64, "server_container_id": "s" * 64,
        },
        "packet_observer": {
            "observer_type": "HOST_TCPDUMP_CLIENT_VETH_ENDPOINT_FILTERED",
            "observer_outside_containers": True, "capture_exit_code": 0,
            "observer_pid": 1234, "interface_role": "DOCKER_INTERNAL_BRIDGE",
            "interface": "br-c05-0266", "bridge_interface": "br-c05-0266",
            "capture_sha256": hashlib.sha256(b"pcap-bytes").hexdigest(),
            "capture_bytes": 64, "packet_counts": counts,
            "filter_rule_applied": variant == "normal",
            "filter_rule_removed": True,
            "filter_rule_family": "bridge" if variant == "normal" else None,
            "filter_rule_table": "mgl5_0266_test" if variant == "normal" else None,
            "filter_rule_comment": "mgl5-0266-test" if variant == "normal" else None,
            "filter_rule_counter_output": "counter packets 6 bytes 384 drop" if variant == "normal" else "",
            "filter_rule_packet_count": 6 if variant == "normal" else 0,
            "external_close_signal_sent": variant == "normal",
            "external_close_host_pid": 4321 if variant == "normal" else None,
            "external_close_container_pid": 17 if variant == "normal" else None,
        },
    }


def test_tcp_timeout_normal_requires_explicit_close_and_unlimited_blocking_socket():
    from metagente_luna_s3.d06_tcp_timeout_oracle import tcp_timeout_oracle
    arguments = {"case_id": "MGL5-INF-0266", "variant": "normal", "fixture": {
        "seed": 266, "timeout_budget": 0, "timeout_mode": "UNLIMITED", "target_mode": "FILTERED",
    }}
    observed = _tcp_timeout_observation("normal")
    assert tcp_timeout_oracle(arguments, observed)["ok"] is True
    observed["application_timeout_applied"] = True
    assert tcp_timeout_oracle(arguments, observed)["ok"] is False
    observed["application_timeout_applied"] = False
    observed["kernel_tcp_timeout"] = True
    assert tcp_timeout_oracle(arguments, observed)["ok"] is False


def test_tcp_timeout_negative_refused_is_not_timeout():
    from metagente_luna_s3.d06_tcp_timeout_oracle import tcp_timeout_oracle
    arguments = {"case_id": "MGL5-INF-0266", "variant": "negative", "fixture": {
        "seed": 266, "timeout_budget": 0, "timeout_mode": "UNLIMITED", "target_mode": "CLOSED",
    }}
    assert tcp_timeout_oracle(arguments, _tcp_timeout_observation("negative"))["ok"] is True


def test_tcp_timeout_boundary_requires_completed_handshake_and_echo():
    from metagente_luna_s3.d06_tcp_timeout_oracle import tcp_timeout_oracle
    arguments = {"case_id": "MGL5-INF-0266", "variant": "boundary", "fixture": {
        "seed": 266, "timeout_budget": 0, "timeout_mode": "UNLIMITED", "target_mode": "LISTENING",
    }}
    observed = _tcp_timeout_observation("boundary")
    assert tcp_timeout_oracle(arguments, observed)["ok"] is True
    observed["payload_echoed"] = False
    assert tcp_timeout_oracle(arguments, observed)["ok"] is False


def test_tcp_timeout_registry_rejects_finite_application_budget():
    import jsonschema

    from metagente_luna_s3.registry import REGISTRY
    capability = REGISTRY["d06_tcp_timeout"]
    valid = {"case_id": "MGL5-INF-0266", "variant": "normal", "fixture": {
        "seed": 266, "timeout_budget": 0, "timeout_mode": "UNLIMITED", "target_mode": "FILTERED",
    }}
    jsonschema.validate(valid, capability.input_schema)
    invalid = {**valid, "fixture": {**valid["fixture"], "timeout_budget": 0.2}}
    try:
        jsonschema.validate(invalid, capability.input_schema)
    except jsonschema.ValidationError:
        pass
    else:
        raise AssertionError("finite application timeout must be rejected by the 0266 schema")
