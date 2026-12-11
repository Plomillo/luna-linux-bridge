"""Source-bound document cases INF-0340..0350. No packets and no sleeps."""
from __future__ import annotations

_NUMBERS = tuple(range(340, 351))

_PROVENANCE = {
    340: "Source requires a three-level document and a nested-field lookup that returns that document's leaf.",
    341: "Source requires indexed and scanned JSON searches to return the same ids, with the plan difference recorded.",
    342: "Source literal is a two-second TTL. Expiry is decided on a logical clock, without sleeping.",
    343: "Source requires invalidation so a cached read does not serve a stale source version.",
    344: "Source requires five known vectors and the exact nearest neighbor under squared L2.",
    345: "Source requires cosine, L2, and inner product to match the reference without swapping metrics.",
    346: "Source requires five nodes and four edges whose counts and adjacency match the fixture.",
    347: "Source requires a directed cycle on four nodes and a witness path.",
    348: "Source requires deletion of a referenced parent without cascade to be rejected.",
    349: "Source literals are 100 requests and a pool maximum of 10, with no orphaned connections.",
    350: "Source literal is 100 records recovered after close and restart, with matching logical hashes and a complete log.",
}

_NORMAL = {
    340: {"document": {"a": {"b": {"c": "hit"}}}, "path": ["a", "b", "c"]},
    341: {
        "documents": [
            {"id": "1", "color": "red"},
            {"id": "2", "color": "blue"},
            {"id": "3", "color": "red"},
        ],
        "query": {"field": "color", "equals": "red"},
        "index_mode": "consistent",
    },
    342: {"ttl_s": 2, "read_at_s": 3, "claims_expired": False},
    343: {"source_version": 2, "cached_version": 1, "invalidate": True},
    344: {"vectors": [[0, 0], [3, 0], [0, 4], [5, 5], [1, 1]], "query": [0, 0]},
    345: {"left": [3, 4], "right": [3, 4]},
    346: {"nodes": ["a", "b", "c", "d", "e"], "edges": [["a", "b"], ["b", "c"], ["c", "d"], ["d", "e"]]},
    347: {"nodes": ["a", "b", "c", "d"], "edges": [["a", "b"], ["b", "c"], ["c", "a"]]},
    348: {"parent": "p", "children": ["c1", "c2"], "cascade": False},
    349: {"requests": 100, "pool_max": 10, "leak": False},
    350: {"count": 100, "truncate": False},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d07_document_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number, **_NORMAL[number]},
        },
        "fixture_provenance": _PROVENANCE[number],
    }
    for number in _NUMBERS
]
