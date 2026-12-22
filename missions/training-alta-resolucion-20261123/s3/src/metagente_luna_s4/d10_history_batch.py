"""Source-bound Git history cases. Local repositories only."""
from __future__ import annotations

_NUMBERS = (455, 456, 457, 458, 460, 461, 462)

_PROVENANCE = {
    455: "Source requires a linear branch merge to fast-forward when that mode is requested.",
    456: "Source requires a same-line edit to conflict and a reviewed resolution to become the committed content.",
    457: "Source requires aborting a conflicted merge to restore the pre-merge commit.",
    458: "Source requires two disjoint commits to rebase onto the new base with the expected parent.",
    460: "Source requires an isolated commit to be cherry-picked and traced to its source.",
    461: "Source requires a line-adding commit to be reverted without deleting history.",
    462: "Source requires a soft reset to move HEAD back while leaving the change staged.",
}

_NORMAL = {
    455: {"ahead": 1, "diverge": False},
    456: {"resolve": "resolved\n"},
    457: {"start_merge": True, "abort": True},
    458: {"unique": True, "missing_upstream": False},
    460: {"conflict": False, "blank": False},
    461: {"dirty": False, "empty_start": False},
    462: {"mode": "soft", "steps": 1},
}

_NEGATIVE = {
    455: {"ahead": 1, "diverge": True},
    456: {},
    457: {"start_merge": True, "abort": False},
    458: {"unique": True, "missing_upstream": True},
    460: {"conflict": True, "blank": False},
    461: {"dirty": True, "empty_start": False},
    462: {"mode": "hard", "steps": 1},
}

_BOUNDARY = {
    455: {"ahead": 0, "diverge": False},
    456: {"resolve": ""},
    457: {"start_merge": False, "abort": True},
    458: {"unique": False, "missing_upstream": False},
    460: {"conflict": False, "blank": True},
    461: {"dirty": False, "empty_start": True},
    462: {"mode": "soft", "steps": 0},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d10_history_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number, **_NORMAL[number]},
        },
        "fixture_provenance": _PROVENANCE[number],
    }
    for number in _NUMBERS
]
NEGATIVE = _NEGATIVE
BOUNDARY = _BOUNDARY
