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
,
    {
        "case_id": "MGL5-INF-0452",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0452", "variant": "normal", "fixture": {"seed": 452}},
        "fixture_provenance": "Create an ephemeral local Git repository; set the author and committer identity in repository-local configuration; commit a deterministic README; inspect the identity with git show. Boundary control uses a one-character identity; negative control omits identity and requires Git to reject the commit.",
    },
    {
        "case_id": "MGL5-INF-0453",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0453", "variant": "normal", "fixture": {"seed": 453}},
        "fixture_provenance": "Create two deterministic commits in an ephemeral local repository and compare independently rehashed commit objects. Negative control attempts a no-op commit; boundary control changes exactly one byte.",
    },
    {
        "case_id": "MGL5-INF-0454",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0454", "variant": "normal", "fixture": {"seed": 454}},
        "fixture_provenance": "Create and switch to a local feature branch; inspect symbolic HEAD and refs/heads. Negative control requests an invalid branch name; boundary control uses the one-character branch x.",
    },
    {
        "case_id": "MGL5-INF-0455",
        "capability_id": "d10_git_repo_init",
        "arguments": {"case_id": "MGL5-INF-0455", "variant": "normal", "fixture": {"seed": 455}},
        "fixture_provenance": "Create a base and feature commit, then perform git merge --ff-only. Negative control creates divergent histories and requires ff-only merge rejection; boundary control fast-forwards an empty commit.",
    }
]