"""Versioned runtime capability registry consumed by M03.

Capabilities are executable-adapter contracts, not user-created labels. A
component may provide or require only a capability declared for its registered
engine. The registry is deliberately conservative: the M10 -> M16 bytecode
handoff is the first field-level executable edge; other adapters expose only
their opaque receipt capability until a typed handoff is implemented.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

CAPABILITY_REGISTRY_VERSION = "UF-RUNTIME-CAPABILITIES-1"

_GENERIC = {"engine-result": {"version": "1", "source_path_prefix": "/result"}}

ENGINE_CAPABILITY_REGISTRY: dict[str, dict[str, Any]] = {
    "M01": {
        "provides": {
            **_GENERIC,
            "semantic-classification": {"version": "1", "source_path_prefix": "/result"},
            "classified-planning-objective": {"version": "1", "source_path_prefix": "/result/planning_objective"},
            "classified-planning-deliverable": {"version": "1", "source_path_prefix": "/result/planning_deliverable"},
        },
        "requires": {},
    },
    "M02": {
        "provides": {**_GENERIC, "validated-plan": {"version": "1", "source_path_prefix": "/result"}},
        "requires": {
            "classified-planning-objective": {"version": "1", "target_path_prefix": "/objective"},
            "classified-planning-deliverable": {"version": "1", "target_path_prefix": "/deliverables/"},
        },
    },
    "M03": {"provides": {**_GENERIC, "resolved-component-graph": {"version": "1", "source_path_prefix": "/result"}},"requires": {}},
    "M04": {"provides": {**_GENERIC, "software-build": {"version": "1", "source_path_prefix": "/result"}},"provides": {**_GENERIC, "software-build": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M05": {"provides": {**_GENERIC, "operating-system-build": {"version": "1", "source_path_prefix": "/result"}},"provides": {**_GENERIC, "operating-system-build": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M06": {"provides": {**_GENERIC, "artifact-lifecycle": {"version": "1", "source_path_prefix": "/result"}},"provides": {**_GENERIC, "artifact-lifecycle": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M07": {
        "provides": {
            **_GENERIC,
            "isolated-execution": {"version": "1", "source_path_prefix": "/result"},
            "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"},
            "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"},
        },
        "requires": {},
    },
    "M08": {
        "provides": {
            **_GENERIC,
            "trained-model": {"version": "1", "source_path_prefix": "/result"},
            "trained-model-metric": {"version": "1", "source_path_prefix": "/result/mean_squared_error"},
        },
        "requires": {"validated-dataset": {"version": "1", "target_path_prefix": "/training_data"}},
        "required_payload_fields": ["training_data"],
    },
    "M09": {
        "provides": {**_GENERIC, "validated-dataset": {"version": "1", "source_path_prefix": "/result/valid_records"}},
        "requires": {},
        "required_payload_fields": ["schema", "records"],
    },
    "M10": {
        "provides": {
            **_GENERIC,
            "python-bytecode": {"version": "1", "source_path_prefix": "/result/artifacts/"},
        },
        "requires": {},
        "required_payload_fields": ["sources"],
    },
    "M11": {"provides": {**_GENERIC, "interface-contracts": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}},"requires": {}},
    "M12": {"provides": {**_GENERIC, "diagnostic-report": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M13": {
        "provides": {
            **_GENERIC,
            "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/report_content"},
            "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/report_sha256"},
        },
        "requires": {"trained-model-metric": {"version": "1", "target_path_prefix": "/candidate_metrics/"}},
        "required_payload_fields": ["baseline_metrics", "candidate_metrics"],
    },
    "M14": {
        "provides": {**_GENERIC, "acceptance-report": {"version": "1", "source_path_prefix": "/result"}},
        "requires": {
            "acceptance-evidence": {"version": "1", "target_path_prefix": "/test_results/"},
            "acceptance-evidence-digest": {"version": "1", "target_path_prefix": "/test_results/"},
            "acceptance-status": {"version": "1", "target_path_prefix": "/test_results/"},
        },
        "required_payload_fields": ["acceptance_criteria", "test_results"],
    },
    "M15": {
        "provides": {
            **_GENERIC,
            "security-report": {"version": "1", "source_path_prefix": "/result"},
            "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"},
            "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"},
        },
        "requires": {},
    },
    "M16": {
        "provides": {
            **_GENERIC,
            "package-artifact": {"version": "1", "source_path_prefix": "/result/package_base64"},
        },
        "requires": {
            "python-bytecode": {"version": "1", "target_path_prefix": "/files/"},
        },
        "required_payload_fields": ["files"],
    },
    "M17": {"provides": {**_GENERIC, "attestation-report": {"version": "1", "source_path_prefix": "/result"}},"requires": {}},
    "M18": {"provides": {**_GENERIC, "telemetry-report": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M19": {"provides": {**_GENERIC, "quantized-model": {"version": "1", "source_path_prefix": "/result/quantized_json_base64"}}, "requires": {}},
    "M20": {
        "provides": {**_GENERIC, "compressed-artifact": {"version": "1", "source_path_prefix": "/result"}},
        "requires": {"quantized-model": {"version": "1", "target_path_prefix": "/content_base64"}},
        "required_payload_fields": ["content_base64"],
    },
    "M21": {"provides": {**_GENERIC, "pruned-model": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M22": {
        "provides": {
            **_GENERIC,
            "compiler-output": {"version": "1", "source_path_prefix": "/result"},
            "lexical-source": {"version": "1", "source_path_prefix": "/result/source_text"},
        },
        "requires": {},
        "required_payload_fields": ["source", "token_specs"],
    },
    "M23": {
        "provides": {**_GENERIC, "interop-contract": {"version": "1", "source_path_prefix": "/result"}},
        "requires": {"lexical-source": {"version": "1", "target_path_prefix": "/expression"}},
        "required_payload_fields": ["expression"],
    },
    "M24": {"provides": {**_GENERIC, "transformed-artifact": {"version": "1", "source_path_prefix": "/result"}},"requires": {}},
    "M25": {"provides": {**_GENERIC, "image-artifact": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M26": {"provides": {**_GENERIC, "audio-artifact": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
    "M27": {"provides": {**_GENERIC, "video-artifact": {"version": "1", "source_path_prefix": "/result"}, "acceptance-evidence": {"version": "1", "source_path_prefix": "/result/evidence_content"}, "acceptance-evidence-digest": {"version": "1", "source_path_prefix": "/result/evidence_sha256"}, "acceptance-status": {"version": "1", "source_path_prefix": "/result/acceptance_status"}}, "requires": {}},
}


def validate_runtime_registry(adapter_ids: set[str]) -> dict[str, Any]:
    if set(ENGINE_CAPABILITY_REGISTRY) != adapter_ids:
        missing = sorted(adapter_ids - set(ENGINE_CAPABILITY_REGISTRY))
        stale = sorted(set(ENGINE_CAPABILITY_REGISTRY) - adapter_ids)
        raise ValueError(f"capability registry/runtime adapter mismatch: missing={missing}, stale={stale}")
    canonical = json.dumps(
        {"version": CAPABILITY_REGISTRY_VERSION, "engines": ENGINE_CAPABILITY_REGISTRY},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return {
        "version": CAPABILITY_REGISTRY_VERSION,
        "registered_engine_count": len(ENGINE_CAPABILITY_REGISTRY),
        "registered_capability_count": sum(
            len(item["provides"]) + len(item["requires"])
            for item in ENGINE_CAPABILITY_REGISTRY.values()
        ),
        "registry_sha256": hashlib.sha256(canonical).hexdigest(),
    }
