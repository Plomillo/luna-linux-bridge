"""Source-bound TCP refused case INF-0265; all traffic remains on loopback."""
CASES = [{
    "case_id": "MGL5-INF-0265",
    "capability_id": "d06_tcp_refused",
    "arguments": {"case_id": "MGL5-INF-0265", "variant": "normal", "fixture": {"timeout_seconds": 0.2}},
    "fixture_provenance": "Source requires connection to a closed port in a test container. Executor allocates an ephemeral loopback listener, closes it, then connects to that exact 127.0.0.1 port; no external route or host service is contacted.",
}]

# Distinct source-grounded TCP handshake case; INF-0265 refusal remains unchanged.
CASES.append({
    "case_id": "MGL5-INF-0264",
    "capability_id": "d06_tcp_handshake",
    "arguments": {
        "case_id": "MGL5-INF-0264",
        "variant": "normal",
        "fixture": {"seed": 264, "timeout_seconds": 3.0},
    },
    "fixture_provenance": "FX-MGL5-INF-0264 generated from seed 0264; client/server run in separate containers on an internal-only bridge; host tcpdump independently captures the TCP handshake.",
})
