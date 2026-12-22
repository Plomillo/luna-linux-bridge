"""Source-bound durability cases INF-0331..0334 and INF-0336..0338. No packets and no sleeps."""
from __future__ import annotations

_NUMBERS = (331, 332, 333, 334, 336, 337, 338)

_PROVENANCE = {
    331: "Source requires an interrupted batch migration to resume or revert without an ambiguous state.",
    332: "Source requires a logical export whose import reproduces the same schema and rows.",
    333: "Source requires a physical image whose checksum and admitted version both verify.",
    334: "Source requires restore before an inserted row, keeping that row absent and earlier rows present.",
    336: "Source requires the WAL order and the recovery point at the last commit.",
    337: "Source requires the primary row to be present on the replica within the recorded lag bound.",
    338: "Source literal is a five-second lag metric, and the application must not claim immediate consistency.",
}

_NORMAL = {
    331: {"batches": [["r1"], ["r2"], ["r3"]], "interrupt_after": 1, "policy": "resume"},
    332: {"schema": ["id", "name"], "rows": [{"id": "1", "name": "a"}, {"id": "2", "name": "b"}]},
    333: {"version": 1, "pages": ["aa", "bb"]},
    334: {
        "events": [{"t": 1, "row": "a"}, {"t": 2, "row": "b"}, {"t": 3, "row": "late"}],
        "restore_before": 3,
    },
    336: {
        "records": [
            {"lsn": 1, "op": "insert", "row": "a"},
            {"lsn": 2, "op": "commit"},
            {"lsn": 3, "op": "insert", "row": "b"},
        ]
    },
    337: {"row": "r-337", "max_lag": 1, "replica_lag": 0, "replica_has_row": True},
    338: {"delay_s": 5, "reported_lag_s": 5, "claims_immediate": False},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d07_durability_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number, **_NORMAL[number]},
        },
        "fixture_provenance": _PROVENANCE[number],
    }
    for number in _NUMBERS
]
