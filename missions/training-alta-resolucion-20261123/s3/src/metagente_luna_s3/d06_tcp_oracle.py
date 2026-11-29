"""Independent TCP refusal oracle for INF-0265."""
from __future__ import annotations

def tcp_refused_oracle(arguments: dict, observed: dict) -> dict:
    case_id, variant = arguments.get("case_id"), arguments.get("variant")
    identity = observed.get("case_id") == case_id and observed.get("variant") == variant
    isolated = observed.get("loopback_only") is True and observed.get("external_network_used") is False and observed.get("target") == "127.0.0.1"
    if variant == "normal":
        ok = identity and isolated and observed.get("connected") is False and observed.get("connect_error") == "ECONNREFUSED"
    elif variant == "negative":
        ok = identity and isolated and observed.get("connected") is False and observed.get("connect_error") == "ECONNREFUSED"
    elif variant == "boundary":
        ok = identity and isolated and observed.get("connected") is False and observed.get("connect_error") == "ECONNREFUSED" and observed.get("elapsed_ms", 99999) < arguments.get("fixture", {}).get("timeout_seconds", 0.2) * 1000
    else:
        ok = False
    return {"ok": bool(ok), "method": "independent loopback endpoint identity, connection outcome and refusal classification"}
