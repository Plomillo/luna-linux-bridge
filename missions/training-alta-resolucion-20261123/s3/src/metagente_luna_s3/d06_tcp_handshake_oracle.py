"""Independent adjudicator for MGL5-INF-0264 TCP handshake observations."""
from __future__ import annotations

import re


CASE_ID = "MGL5-INF-0264"


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        arguments.get("case_id") == CASE_ID
        and observed.get("case_id") == CASE_ID
        and observed.get("variant") == arguments.get("variant")
        and observed.get("seed") == arguments.get("fixture", {}).get("seed") == 264
    )


def _topology_valid(observed: dict) -> bool:
    topology = observed.get("container_topology")
    observer = observed.get("packet_observer")
    if not isinstance(topology, dict) or not isinstance(observer, dict):
        return False
    network_id = topology.get("network_id")
    server_id = topology.get("server_container_id")
    client_id = topology.get("client_container_id")
    server_ip = topology.get("server_ip")
    client_ip = topology.get("client_ip")
    capture_path = observer.get("capture_path")
    capture_hash = observer.get("capture_sha256")
    return (
        topology.get("network_internal") is True
        and topology.get("external_egress_disabled") is True
        and topology.get("worker_cap_drop_all") is True
        and topology.get("server_cap_drop_all") is True
        and topology.get("worker_read_only_root") is True
        and topology.get("server_read_only_root") is True
        and topology.get("worker_uid") == 65534
        and topology.get("server_uid") == 65534
        and topology.get("only_network_attached") is True
        and isinstance(network_id, str) and re.fullmatch(r"[0-9a-f]{64}", network_id) is not None
        and isinstance(server_id, str) and len(server_id) >= 12
        and isinstance(client_id, str) and len(client_id) >= 12
        and server_id != client_id
        and isinstance(server_ip, str) and server_ip
        and isinstance(client_ip, str) and client_ip and server_ip != client_ip
        and observer.get("observer_type") == "HOST_TCPDUMP_ANY_INTERFACE_ENDPOINT_FILTERED"
        and observer.get("observer_outside_containers") is True
        and observer.get("capture_exit_code") == 0
        and isinstance(observer.get("observer_pid"), int)
        and observer.get("interface") == "any"
        and isinstance(observer.get("capture_filter"), str)
        and server_ip in observer["capture_filter"]
        and client_ip in observer["capture_filter"]
        and isinstance(capture_path, str) and capture_path.endswith(".pcap")
        and isinstance(capture_hash, str) and re.fullmatch(r"[0-9a-f]{64}", capture_hash) is not None
        and isinstance(observer.get("capture_bytes"), int) and observer["capture_bytes"] > 24
    )


def tcp_handshake_oracle(arguments: dict, observed: dict) -> dict:
    """The primary oracle consumes client outcome plus independently captured packets."""
    if not isinstance(observed, dict) or not _identity(arguments, observed):
        return {"ok": False, "method": "host packet capture plus independent TCP endpoint semantics", "reason": "identity_mismatch"}
    if not _topology_valid(observed):
        return {"ok": False, "method": "host packet capture plus independent TCP endpoint semantics", "reason": "container_or_observer_attestation_invalid"}
    packets = observed.get("packet_observer", {}).get("packet_counts")
    if not isinstance(packets, dict):
        return {"ok": False, "method": "host packet capture plus independent TCP endpoint semantics", "reason": "packet_counts_missing"}

    variant = arguments.get("variant")
    syn = packets.get("syn", 0)
    syn_ack = packets.get("syn_ack", 0)
    ack = packets.get("ack", 0)
    rst = packets.get("rst", 0)

    if variant == "normal":
        ok = (
            observed.get("connected") is True
            and observed.get("connection_completed") is True
            and observed.get("payload_echoed") is True
            and observed.get("connect_error") is None
            and observed.get("external_network_used") is False
            and syn >= 1 and syn_ack >= 1 and ack >= 1
        )
        reason = "completed_tcp_connection_with_observed_syn_synack_ack" if ok else "tcp_handshake_or_payload_not_completed"
    elif variant == "negative":
        ok = (
            observed.get("connected") is False
            and observed.get("connection_completed") is False
            and observed.get("connect_error") == "ConnectionRefusedError"
            and observed.get("external_network_used") is False
            and syn >= 1 and syn_ack == 0 and rst >= 1
        )
        reason = "negative_connection_refused_and_not_accepted" if ok else "negative_control_was_accepted_or_not_observed"
    elif variant == "boundary":
        ok = (
            observed.get("connected") is True
            and observed.get("connection_completed") is True
            and observed.get("payload_echoed") is True
            and observed.get("payload_size_bytes") == 1
            and observed.get("connect_error") is None
            and observed.get("external_network_used") is False
            and syn >= 1 and syn_ack >= 1 and ack >= 1
        )
        reason = "one_byte_boundary_handshake_completed" if ok else "boundary_handshake_not_completed"
    else:
        ok = False
        reason = "unsupported_variant"
    return {
        "ok": bool(ok),
        "method": "host packet capture plus independent TCP endpoint semantics",
        "reason": reason,
        "packet_counts": {"syn": syn, "syn_ack": syn_ack, "ack": ack, "rst": rst},
    }
