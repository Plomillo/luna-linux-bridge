"""Independent semantic adjudicator for MGL5-INF-0266 TCP timeout."""
from __future__ import annotations

import re

CASE_ID = "MGL5-INF-0266"


def tcp_timeout_oracle(arguments: dict, observed: dict) -> dict:
    variant = arguments.get("variant")
    fixture = arguments.get("fixture") or {}
    identity = (
        arguments.get("case_id") == CASE_ID
        and observed.get("case_id") == CASE_ID
        and observed.get("variant") == variant
        and observed.get("seed") == fixture.get("seed") == 266
    )
    blocking = (
        observed.get("timeout_budget") == 0
        and observed.get("timeout_mode") == "UNLIMITED"
        and observed.get("application_timeout_applied") is False
        and observed.get("socket_timeout_seconds") is None
        and observed.get("socket_blocking") is True
        and observed.get("application_deadline") is None
    )
    isolated = (
        observed.get("external_network_used") is False
        and observed.get("server_host") == "server"
        and isinstance(observed.get("server_port"), int)
        and isinstance(observed.get("target_port"), int)
    )
    topology = observed.get("container_topology")
    observer = observed.get("packet_observer")
    topology_ok = (
        isinstance(topology, dict)
        and topology.get("client_network_internal") is True
        and topology.get("server_network_internal") is True
        and topology.get("external_egress_disabled") is True
        and topology.get("client_uid") == 65534
        and topology.get("server_uid") == 65534
        and topology.get("client_cap_drop_all") is True
        and topology.get("server_cap_drop_all") is True
        and topology.get("client_read_only_root") is True
        and topology.get("server_read_only_root") is True
        and topology.get("only_network_attached") is True
        and topology.get("network_internal") is True
        and isinstance(topology.get("network_id"), str)
        and re.fullmatch(r"[0-9a-f]{64}", topology.get("network_id", "")) is not None
        and topology.get("client_network_id") == topology.get("server_network_id") == topology.get("network_id")
        and topology.get("client_network_bridge") == topology.get("server_network_bridge")
        and isinstance(topology.get("client_veth"), str)
        and isinstance(topology.get("server_veth"), str)
        and topology.get("client_veth") != topology.get("server_veth")
        and topology.get("client_veth_bridge_master_at_start") is True
        and topology.get("server_veth_bridge_master_at_start") is True
        and topology.get("client_container_id") != topology.get("server_container_id")
    )
    observer_ok = (
        isinstance(observer, dict)
        and observer.get("observer_type") == "HOST_TCPDUMP_CLIENT_VETH_ENDPOINT_FILTERED"
        and observer.get("observer_outside_containers") is True
        and observer.get("interface_role") == "DOCKER_INTERNAL_BRIDGE"
        and observer.get("interface") == (topology.get("client_network_bridge") if isinstance(topology, dict) else None)
        and observer.get("bridge_interface") == (topology.get("client_network_bridge") if isinstance(topology, dict) else None)
        and observer.get("capture_exit_code") == 0
        and isinstance(observer.get("capture_sha256"), str)
        and re.fullmatch(r"[0-9a-f]{64}", observer.get("capture_sha256", "")) is not None
        and isinstance(observer.get("capture_bytes"), int)
        and observer.get("capture_bytes", 0) > 24
    )
    counts = observer.get("packet_counts") if observer_ok else None
    if not identity or not blocking or not isolated or not topology_ok or not observer_ok or not isinstance(counts, dict):
        return {"ok": False, "method": "independent TCP semantics plus host-side packet observation", "reason": "identity_blocking_isolation_or_observer_invalid"}

    syn, syn_ack, ack, rst = (counts.get(k, 0) for k in ("syn", "syn_ack", "ack", "rst"))
    if variant == "normal":
        ok = (
            fixture.get("target_mode") == "FILTERED"
            and observed.get("connected") is False
            and observed.get("kernel_tcp_timeout") is False
            and observed.get("connect_errno") is None
            and observed.get("connection_refused") is False
            and observed.get("explicit_close_requested") is True
            and observed.get("socket_close_reason") == "EXPLICIT_EXTERNAL_CONTROLLER_SIGUSR1"
            and syn >= 2 and syn_ack == 0 and ack == 0 and rst == 0
            and observer.get("filter_rule_applied") is True
            and observer.get("filter_rule_removed") is True
            and observer.get("filter_rule_family") == "bridge"
            and isinstance(observer.get("filter_rule_table"), str)
            and isinstance(observer.get("filter_rule_comment"), str)
            and observer.get("filter_rule_packet_count", 0) >= 2
            and observer.get("external_close_signal_sent") is True
            and isinstance(observer.get("external_close_host_pid"), int)
            and observer.get("external_close_host_pid", 0) > 0
            and isinstance(observer.get("external_close_container_pid"), int)
            and observer.get("external_close_container_pid", 0) > 0
        )
        reason = "pending_filtered_TCP_socket_explicitly_closed_after_observed_retransmission" if ok else "filtered_TCP_connection_did_not_meet_explicit_close_contract"
    elif variant == "negative":
        ok = (
            fixture.get("target_mode") == "CLOSED"
            and observed.get("connected") is False
            and observed.get("connection_refused") is True
            and observed.get("connect_errno") == 111
            and observed.get("kernel_tcp_timeout") is False
            and syn >= 1 and syn_ack == 0 and rst >= 1
        )
        reason = "negative_control_refused_not_timeout" if ok else "negative_control_not_distinguished_from_timeout"
    elif variant == "boundary":
        ok = (
            fixture.get("target_mode") == "LISTENING"
            and observed.get("connected") is True
            and observed.get("connection_completed") is True
            and observed.get("payload_echoed") is True
            and observed.get("connect_error") is None
            and syn >= 1 and syn_ack >= 1 and ack >= 1 and rst == 0
        )
        reason = "boundary_blocking_connection_completed" if ok else "boundary_connection_did_not_complete"
    else:
        ok = False
        reason = "unsupported_variant"
    return {
        "ok": bool(ok),
        "method": "independent TCP semantics plus host-side packet observation",
        "reason": reason,
        "packet_counts": {"syn": syn, "syn_ack": syn_ack, "ack": ack, "rst": rst},
        "timeout_budget": "UNLIMITED",
        "application_timeout_applied": False,
    }
