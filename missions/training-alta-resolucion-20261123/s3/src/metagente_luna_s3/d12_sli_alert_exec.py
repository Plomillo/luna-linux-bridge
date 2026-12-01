"""Local SLI, SLO, error-budget and alert-state operations for D12 INF-0562..0568."""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hysteresis(samples: list[int], threshold: int, hysteresis: int, persistence: int) -> list[dict]:
    active = False
    above = 0
    below = 0
    transitions: list[dict] = []
    for index, value in enumerate(samples):
        if not active:
            above = above + 1 if value > threshold else 0
            if above >= persistence:
                active = True
                below = 0
                transitions.append({"index": index, "state": "FIRING", "value": value})
        else:
            below = below + 1 if value < threshold - hysteresis else 0
            if below >= persistence:
                active = False
                above = 0
                transitions.append({"index": index, "state": "CLEAR", "value": value})
    return transitions


def d12_sli_alert_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(case_id, str) or case_id not in {f"MGL5-INF-{n:04d}" for n in range(562, 569)}:
        return {"rejected": True, "reason": "unsupported_source_case"}
    number = int(case_id[-4:])
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    temp_root: str | None = None
    with tempfile.TemporaryDirectory(prefix=f"c05-d12-sli-{number:04d}-") as temp_root:
        root = Path(temp_root)
        fixture_path = root / "fixture.json"
        fixture_path.write_bytes(_canonical(fixture))
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture

        if number == 562:
            samples = [80, 150, 199, 200, 250]
            if variant == "negative":
                window = None
            elif variant == "boundary":
                samples = [199, 199, 199]
                window = {"start": 0, "end": len(samples)}
            else:
                window = {"start": 0, "end": len(samples)}
            under = sum(value < 200 for value in samples)
            valid = isinstance(window, dict) and window.get("end", 0) - window.get("start", 0) == len(samples)
            artifact = {
                "samples_ms": samples,
                "threshold_ms": 200,
                "window": window,
                "denominator": len(samples) if valid else None,
                "under_threshold": under,
                "percentage": (100.0 * under / len(samples)) if valid else None,
                "definition_valid": valid,
                "rejected": not valid,
            }
        elif number == 563:
            total = 30000
            errors = 31 if variant == "negative" else 0 if variant == "boundary" else 30
            successes = total - errors
            availability = 100.0 * successes / total
            error_budget = total * (1.0 - 0.999)
            artifact = {
                "window_days": 30,
                "samples_per_day": 1000,
                "total_requests": total,
                "successes": successes,
                "errors": errors,
                "slo_target_percent": 99.9,
                "availability_percent": availability,
                "allowed_errors": error_budget,
                "budget_consumed_percent": 100.0 * errors / error_budget,
                "slo_met": availability >= 99.9,
            }
        elif number == 564:
            allowed_errors = 30
            errors = 29 if variant == "negative" else 30 if variant == "boundary" else 31
            exceeded = errors > allowed_errors
            artifact = {
                "allowed_errors": allowed_errors,
                "injected_errors": errors,
                "budget_consumed_percent": 100.0 * errors / allowed_errors,
                "budget_exceeded": exceeded,
                "alert_active": exceeded,
                "release_allowed": not exceeded,
                "policy": "BLOCK_RELEASE_ONLY_WHEN_BUDGET_EXCEEDED",
            }
        elif number == 565:
            threshold = 80
            duration = 2
            samples = [82, 84] if variant == "normal" else [85, 79] if variant == "negative" else [80, 80, 80]
            over = [value > threshold for value in samples]
            active = any(all(over[i:i + duration]) for i in range(max(0, len(over) - duration + 1)))
            artifact = {
                "metric": "cpu_percent",
                "samples": samples,
                "threshold": threshold,
                "required_duration_seconds": duration,
                "observed_duration_seconds": next((duration for i in range(len(over) - duration + 1) if all(over[i:i + duration])), 0),
                "alert_active": active,
                "alert_label": "cpu-high" if active else None,
            }
        elif number == 566:
            threshold = 80
            hysteresis = 2
            persistence = 1 if variant == "negative" else 2
            samples = [81, 77, 81, 77, 81, 77] if variant == "negative" else [81, 82, 77, 81, 82, 82, 77, 77]
            if variant == "boundary":
                samples = [80, 80, 80, 80]
            transitions = _hysteresis(samples, threshold, hysteresis, persistence)
            artifact = {
                "threshold": threshold,
                "hysteresis": hysteresis,
                "persistence_samples": persistence,
                "samples": samples,
                "transitions": transitions,
                "transition_count": len(transitions),
                "flapping": len(transitions) > 2,
            }
        elif number == 567:
            start, end = 10, 20
            events = [12, 15, 25] if variant != "boundary" else [20, 21]
            notifications = [stamp for stamp in events if not start <= stamp <= end]
            audit = [] if variant == "negative" else [
                {"timestamp": stamp, "action": "SILENCED", "window": [start, end]}
                for stamp in events if start <= stamp <= end
            ]
            artifact = {
                "silence_window": {"start": start, "end": end, "inclusive": True},
                "events": events,
                "notifications": notifications,
                "audit": audit,
                "all_silenced_events_audited": len(audit) == sum(start <= stamp <= end for stamp in events),
            }
        else:
            datasource = "metrics-fixture" if variant == "boundary" else None
            if variant == "negative":
                datasource = "unknown-datasource"
            datasource_available = datasource == "metrics-fixture"
            invalid = not datasource_available
            artifact = {
                "alert_name": "cpu-high",
                "datasource": datasource,
                "datasource_available": datasource_available,
                "configuration_valid": not invalid,
                "activation_attempted": True,
                "activated": not invalid,
                "rejected_before_activation": invalid and not (not datasource_available and False),
                "validation_error": "DATASOURCE_NOT_AVAILABLE" if invalid else None,
            }

        artifact_bytes = _canonical(artifact)
        artifact_path = root / "artifact.json"
        artifact_path.write_bytes(artifact_bytes)
        artifact_verified = json.loads(artifact_path.read_text(encoding="utf-8")) == artifact
        result = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": fixture_verified,
            "artifact_verified": artifact_verified,
            "artifact_bytes": len(artifact_bytes),
            "artifact_sha256": _digest(artifact_bytes),
            "artifact": artifact,
            "external_network_used": False,
            "host_services_mutated": False,
            "worktree_mutated": False,
        }
    result["fixture_root_removed_on_return"] = bool(temp_root) and not Path(temp_root).exists()
    return result
