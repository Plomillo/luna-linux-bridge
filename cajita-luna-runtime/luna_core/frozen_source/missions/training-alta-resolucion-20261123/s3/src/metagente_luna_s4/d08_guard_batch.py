"""Source-bound guard cases. Logical checks only; no packets and no sleeps."""
from __future__ import annotations

_NUMBERS = (389, 391, 394, 395, 397, 399, 400)
_LINKS = ("source", "commit", "dependency", "build", "signature", "artifact")
_CHAIN = {
    "source": "src-0400",
    "commit": "commit-0400",
    "dependency": "dep-0400",
    "build": "build-0400",
    "signature": "sig-0400",
    "artifact": "artifact-0400",
}

_PROVENANCE = {
    389: "Source requires a typed parser corpus to stay inside capacity. The probe compares integers and does not invoke ASan or copy bytes.",
    391: "Source requires exclusive creation to reject a symlink label and an existing name. The probe does not create a file or sleep.",
    394: "Source requires the effective deny list to equal the declared profile. The probe does not install seccomp.",
    395: "Source requires an egress decision that blocks the attempt and keeps evidence. The probe does not open a socket.",
    397: "Source requires isolation, update, and verification, in that order, without dropping evidence.",
    399: "Source requires previously fixed threats to stay unreproduced. The probe reads a typed sheet and does not replay an exploit.",
    400: "Source requires source, commit, dependency, build, signature, and artifact evidence, with no empty or copied link.",
}


def _chain(signature: str, dependency: str) -> list[dict[str, str]]:
    values = dict(_CHAIN)
    values["signature"] = signature
    values["dependency"] = dependency
    return [{"name": name, "evidence": values[name]} for name in _LINKS]


_NORMAL = {
    389: {"records": [{"offset": 0, "length": 4, "capacity": 8}]},
    391: {"path_kind": "missing", "exclusive": True, "recheck": True},
    394: {
        "declared": ["connect", "mount", "ptrace"],
        "effective": ["connect", "mount", "ptrace"],
        "install": False,
    },
    395: {
        "target": "https://foreign.example",
        "allowlist": ["https://fixture.example"],
        "egress": False,
        "bypass": False,
    },
    397: {"severity": "critical", "isolate": True, "update": True, "verify": True, "delete_evidence": False},
    399: {"threats": [{"id": "T1", "fixed": True, "reproduced": False}]},
    400: {"links": _chain("sig-0400", "dep-0400")},
}

_NEGATIVE = {
    389: {"records": [{"offset": 0, "length": 9, "capacity": 8}]},
    391: {"path_kind": "symlink", "exclusive": True, "recheck": True},
    394: {
        "declared": ["connect", "mount", "ptrace"],
        "effective": ["mount", "ptrace"],
        "install": False,
    },
    395: {
        "target": "https://foreign.example",
        "allowlist": ["https://fixture.example"],
        "egress": False,
        "bypass": True,
    },
    397: {"severity": "critical", "isolate": True, "update": True, "verify": True, "delete_evidence": True},
    399: {"threats": [{"id": "T1", "fixed": True, "reproduced": True}]},
    400: {"links": _chain("sig-0400", "")},
}

_BOUNDARY = {
    389: {"records": [{"offset": 0, "length": 8, "capacity": 8}]},
    391: {"path_kind": "regular", "exclusive": True, "recheck": True},
    394: {"declared": ["connect"], "effective": ["connect"], "install": False},
    395: {
        "target": "https://fixture.example",
        "allowlist": ["https://fixture.example"],
        "egress": False,
        "bypass": False,
    },
    397: {"severity": "critical", "isolate": True, "update": True, "verify": False, "delete_evidence": False},
    399: {"threats": [
        {"id": "T1", "fixed": True, "reproduced": False},
        {"id": "T2", "fixed": False, "reproduced": False},
    ]},
    400: {"links": _chain("commit-0400", "dep-0400")},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d08_guard_probe",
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
