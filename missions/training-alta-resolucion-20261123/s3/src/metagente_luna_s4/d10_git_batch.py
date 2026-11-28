"""Source-bound Git initialization case INF-0451."""
from __future__ import annotations

CASES = [
    {
        "case_id": "MGL5-INF-0451",
        "capability_id": "d10_git_repo_init",
        "arguments": {
            "case_id": "MGL5-INF-0451",
            "variant": "normal",
            "fixture": {"seed": 451},
        },
        "fixture_provenance": "The source directs creation of a typed minimal fixture with seed 0451. The executor creates an ephemeral local Git repository, commits a deterministic README, and removes the repository after evidence capture; no remote is configured.",
    }
]
