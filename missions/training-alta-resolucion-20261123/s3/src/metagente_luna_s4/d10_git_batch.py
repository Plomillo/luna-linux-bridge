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


CASES.extend([
    {
        "case_id": "MGL5-INF-0452",
        "capability_id": "d10_git_operations",
        "arguments": {
            "case_id": "MGL5-INF-0452",
            "variant": "normal",
            "fixture": {
                "seed": 452,
                "author_name": "C05 Fixture",
                "author_email": "c05-fixture@example.invalid",
                "message": "MGL5-INF-0452 identity",
            },
        },
        "fixture_provenance": "SOURCE_D10_GIT; M01_AMBIGUOUS_RETAINED; M02_OUTLINE_ONLY_NON_AUTHORIZING; typed minimal identity fixture, deterministic local Git repository, no remote.",
        "negative_fixture": {
            "case_id": "MGL5-INF-0452",
            "variant": "negative",
            "fixture": {
                "seed": 452,
                "author_name": "C05 Fixture",
                "author_email": "",
                "message": "MGL5-INF-0452 missing identity",
            },
        },
        "boundary_fixture": {
            "case_id": "MGL5-INF-0452",
            "variant": "boundary",
            "fixture": {
                "seed": 452,
                "author_name": "A",
                "author_email": "a@b.invalid",
                "message": "x",
            },
        },
    },
    {
        "case_id": "MGL5-INF-0453",
        "capability_id": "d10_git_operations",
        "arguments": {
            "case_id": "MGL5-INF-0453",
            "variant": "normal",
            "fixture": {
                "seed": 453,
                "before_content_hex": "6265666f72650a",
                "after_content_hex": "61667465720a",
            },
        },
        "fixture_provenance": "SOURCE_D10_GIT; M01_AMBIGUOUS_RETAINED; M02_OUTLINE_ONLY_NON_AUTHORIZING; deterministic before/after file bytes in an isolated local repository.",
        "negative_fixture": {
            "case_id": "MGL5-INF-0453",
            "variant": "negative",
            "fixture": {
                "seed": 453,
                "before_content_hex": "6265666f72650a",
                "after_content_hex": "61667465720a",
            },
        },
        "boundary_fixture": {
            "case_id": "MGL5-INF-0453",
            "variant": "boundary",
            "fixture": {
                "seed": 453,
                "before_content_hex": "6265666f72650a",
                "after_content_hex": "",
            },
        },
    },
    {
        "case_id": "MGL5-INF-0454",
        "capability_id": "d10_git_operations",
        "arguments": {
            "case_id": "MGL5-INF-0454",
            "variant": "normal",
            "fixture": {"seed": 454, "branch_name": "feature"},
        },
        "fixture_provenance": "SOURCE_D10_GIT; M01_AMBIGUOUS_RETAINED; M02_OUTLINE_ONLY_NON_AUTHORIZING; deterministic feature branch created and selected in an isolated local repository.",
        "negative_fixture": {
            "case_id": "MGL5-INF-0454",
            "variant": "negative",
            "fixture": {"seed": 454, "branch_name": "missing"},
        },
        "boundary_fixture": {
            "case_id": "MGL5-INF-0454",
            "variant": "boundary",
            "fixture": {"seed": 454, "branch_name": "feature"},
        },
    },
])
