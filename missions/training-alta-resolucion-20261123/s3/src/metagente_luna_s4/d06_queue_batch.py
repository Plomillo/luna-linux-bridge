"""Source-bound queue cases INF-0295..0299. The probes send no packets."""
from __future__ import annotations

_PROVENANCE = {
    295: "Source requires one persistent effect when the same message id is delivered again.",
    296: "Source requires sequence 1,2,3 on one partition to satisfy the order contract.",
    297: "Source requires backpressure or a controlled rejection when a bounded queue is full, without silent loss.",
    298: "Source requires exactly the configured retries after two transient failures, with the backoff recorded.",
    299: "Source requires one confirmed logical effect when two clients repeat the same key.",
}

_NORMAL = {
    295: {"messages": [{"id": "295-a", "effect": "write"}, {"id": "295-a", "effect": "write"}]},
    296: {"sequence": [1, 2, 3]},
    297: {"capacity": 2, "messages": ["a", "b", "c"]},
    298: {"failures_before_success": 2, "max_attempts": 3},
    299: {
        "operations": [
            {"key": "k-299", "client": "c1", "effect": "write"},
            {"key": "k-299", "client": "c2", "effect": "write"},
        ]
    },
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d06_queue_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number, **_NORMAL[number]},
        },
        "fixture_provenance": _PROVENANCE[number],
    }
    for number in (295, 296, 297, 298, 299)
]
