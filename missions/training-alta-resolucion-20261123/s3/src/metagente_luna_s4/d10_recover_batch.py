"""Source-bound Git recovery cases. Local repositories only."""
from __future__ import annotations

_NUMBERS = (459, 463, 464, 465, 466, 468, 469)

_PROVENANCE = {
    459: "Source requires a rebase conflict to be identified and abort to restore the pre-rebase commit.",
    463: "Source requires confirmation and a checkpoint before a hard reset discards uncommitted data.",
    464: "Source requires a stashed change to be recorded, carried across a branch switch, and restored intact.",
    465: "Source requires bisect to identify the known culprit commit in a prepared history.",
    466: "Source requires an annotated tag to point at the expected commit and carry tagger metadata.",
    468: "Source requires a pre-commit hook to block a malformed file and name the rejecting rule.",
    469: "Source requires an untracked matching file to be ignored while an already tracked file stays visible.",
}

_NORMAL = {
    459: {"rebase": True, "abort": True},
    463: {"confirm": True, "checkpoint": True},
    464: {"save": True, "dirty": True},
    465: {"span": 5, "culprit": 2, "inverted": False},
    466: {"annotated": True, "minimal_message": False},
    468: {"hook": True, "malformed": True},
    469: {"pattern": "*.txt", "negate": False},
}

_NEGATIVE = {
    459: {"rebase": True, "abort": False},
    463: {"confirm": False, "checkpoint": True},
    464: {"save": False, "dirty": True},
    465: {"span": 5, "culprit": 2, "inverted": True},
    466: {"annotated": False, "minimal_message": False},
    468: {"hook": False, "malformed": True},
    469: {"pattern": "", "negate": False},
}

_BOUNDARY = {
    459: {"rebase": False, "abort": True},
    463: {"confirm": True, "checkpoint": False},
    464: {"save": True, "dirty": False},
    465: {"span": 2, "culprit": 1, "inverted": False},
    466: {"annotated": True, "minimal_message": True},
    468: {"hook": True, "malformed": False},
    469: {"pattern": "*.txt", "negate": True},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d10_recover_probe",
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
