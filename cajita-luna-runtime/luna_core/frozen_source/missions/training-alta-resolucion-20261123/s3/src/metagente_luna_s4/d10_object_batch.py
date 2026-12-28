"""Source-bound Git object cases. Local repositories only."""
from __future__ import annotations

_NUMBERS = (472, 473, 474, 475, 476, 477, 478)

_PROVENANCE = {
    472: "Source requires the gitlink and the submodule URL to be recorded.",
    473: "Source requires the difference to be detected and the parent commit to record the new gitlink.",
    474: "Source requires continuity by similarity without claiming absolute identity.",
    475: "Source requires each line to point at a verifiable commit.",
    476: "Source requires git fsck to detect the invalid object.",
    477: "Source requires the history limit to be declared and full history only after unshallow. The source literal depth is 1.",
    478: "Source requires refs and objects to match the origin within mirror scope.",
}

_NORMAL = {
    472: {"present": True, "empty": False},
    473: {"advance": True, "update": True},
    474: {"follow": True, "empty": False},
    475: {"missing": False, "lines": 2},
    476: {"corrupt": True, "delete": False},
    477: {"depth": 1, "deepen": True},
    478: {"mirror": True, "empty": False},
}

_NEGATIVE = {
    472: {"present": False, "empty": False},
    473: {"advance": True, "update": False},
    474: {"follow": False, "empty": False},
    475: {"missing": True, "lines": 2},
    476: {"corrupt": False, "delete": False},
    477: {"depth": 0, "deepen": False},
    478: {"mirror": False, "empty": False},
}

_BOUNDARY = {
    472: {"present": True, "empty": True},
    473: {"advance": False, "update": True},
    474: {"follow": True, "empty": True},
    475: {"missing": False, "lines": 1},
    476: {"corrupt": False, "delete": True},
    477: {"depth": 1, "deepen": False},
    478: {"mirror": True, "empty": True},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d10_object_probe",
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
