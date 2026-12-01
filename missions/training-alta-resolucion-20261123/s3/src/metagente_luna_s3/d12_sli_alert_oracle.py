"""Independent acceptance oracle for D12 SLI, SLO and alert cases INF-0562..0568."""
from __future__ import annotations

import hashlib
import json
import math
import re


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def d12_sli_alert_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-056[2-8]", case_id):
        return {"ok": False, "method": "source case binding"}
    number = int(case_id[-4:])
    if (variant not in {"normal", "negative", "boundary"}
            or not isinstance(fixture, dict) or fixture.get("seed") != number
            or observed.get("case_id") != case_id
            or observed.get("variant") != variant
            or observed.get("seed") != number):
        return {"ok": False, "method": "variant, fixture and observation binding"}
    if (observed.get("fixture_written") is not True
            or observed.get("fixture_verified") is not True
            or observed.get("artifact_verified") is not True
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return {"ok": False, "method": "evidence lifecycle and side-effect isolation"}
    artifact = observed.get("artifact")
    if not isinstance(artifact, dict):
        return {"ok": False, "method": "artifact schema"}
    encoded = _canonical(artifact)
    if (observed.get("artifact_sha256") != hashlib.sha256(encoded).hexdigest()
            or observed.get("artifact_bytes") != len(encoded)):
        return {"ok": False, "method": "artifact digest recomputation"}

    ok = False
    if number == 562:
        samples = artifact.get("samples_ms")
        window = artifact.get("window")
        if variant == "negative":
            ok = (
                artifact.get("definition_valid") is False
                and artifact.get("rejected") is True
                and artifact.get("denominator") is None
                and artifact.get("percentage") is None
            )
        elif isinstance(samples, list) and isinstance(window, dict):
            denominator = len(samples)
            under = sum(value < 200 for value in samples)
            expected = 100.0 * under / denominator if denominator else None
            ok = (
                denominator > 0
                and window.get("end", 0) - window.get("start", 0) == denominator
                and artifact.get("denominator") == denominator
                and artifact.get("under_threshold") == under
                and math.isclose(artifact.get("percentage", -1), expected, abs_tol=1e-9)
                and artifact.get("definition_valid") is True
                and artifact.get("rejected") is False
            )
            if variant == "boundary":
                ok = ok and expected == 100.0
    elif number == 563:
        total = artifact.get("total_requests")
        errors = artifact.get("errors")
        if isinstance(total, int) and total > 0 and isinstance(errors, int):
            availability = 100.0 * (total - errors) / total
            budget = total * (1.0 - 0.999)
            ok = (
                artifact.get("window_days") == 30
                and artifact.get("samples_per_day") == 1000
                and total == 30000
                and artifact.get("successes") == total - errors
                and math.isclose(artifact.get("availability_percent", -1), availability, abs_tol=1e-9)
                and math.isclose(artifact.get("allowed_errors", -1), budget, abs_tol=1e-9)
                and math.isclose(artifact.get("budget_consumed_percent", -1), 100.0 * errors / budget, abs_tol=1e-9)
                and artifact.get("slo_met") is (availability >= 99.9)
            )
            ok = ok and (
                errors == (31 if variant == "negative" else 0 if variant == "boundary" else 30)
            ) and (
                artifact.get("slo_met") is (variant != "negative")
            )
    elif number == 564:
        errors = artifact.get("injected_errors")
        budget = artifact.get("allowed_errors")
        exceeded = isinstance(errors, int) and isinstance(budget, int) and errors > budget
        ok = (
            budget == 30
            and errors == (29 if variant == "negative" else 30 if variant == "boundary" else 31)
            and artifact.get("budget_exceeded") is exceeded
            and artifact.get("alert_active") is exceeded
            and artifact.get("release_allowed") is (not exceeded)
            and artifact.get("policy") == "BLOCK_RELEASE_ONLY_WHEN_BUDGET_EXCEEDED"
            and math.isclose(artifact.get("budget_consumed_percent", -1), 100.0 * errors / budget, abs_tol=1e-9)
        )
    elif number == 565:
        samples = artifact.get("samples")
        threshold = artifact.get("threshold")
        duration = artifact.get("required_duration_seconds")
        over = [value > threshold for value in samples] if isinstance(samples, list) else []
        fired = any(all(over[i:i + duration]) for i in range(max(0, len(over) - duration + 1))) if isinstance(duration, int) else False
        observed_duration = duration if fired else 0
        ok = (
            artifact.get("metric") == "cpu_percent"
            and threshold == 80
            and duration == 2
            and artifact.get("observed_duration_seconds") == observed_duration
            and artifact.get("alert_active") is fired
            and artifact.get("alert_label") == ("cpu-high" if fired else None)
            and fired is (variant == "normal")
        )
    elif number == 566:
        samples = artifact.get("samples")
        persistence = artifact.get("persistence_samples")
        threshold = artifact.get("threshold")
        hysteresis = artifact.get("hysteresis")
        if isinstance(samples, list) and isinstance(persistence, int) and persistence > 0:
            active = False
            above = below = 0
            expected = []
            for index, value in enumerate(samples):
                if not active:
                    above = above + 1 if value > threshold else 0
                    if above >= persistence:
                        active, below = True, 0
                        expected.append({"index": index, "state": "FIRING", "value": value})
                else:
                    below = below + 1 if value < threshold - hysteresis else 0
                    if below >= persistence:
                        active, above = False, 0
                        expected.append({"index": index, "state": "CLEAR", "value": value})
            ok = (
                artifact.get("transitions") == expected
                and artifact.get("transition_count") == len(expected)
                and artifact.get("flapping") is (len(expected) > 2)
                and persistence == (1 if variant == "negative" else 2)
                and (len(expected) > 2 if variant == "negative" else len(expected) == 0 if variant == "boundary" else len(expected) == 2)
            )
    elif number == 567:
        window = artifact.get("silence_window")
        events = artifact.get("events")
        if isinstance(window, dict) and isinstance(events, list):
            start, end = window.get("start"), window.get("end")
            suppressed = [stamp for stamp in events if start <= stamp <= end]
            notifications = [stamp for stamp in events if not start <= stamp <= end]
            audit = artifact.get("audit", [])
            ok = (
                window.get("inclusive") is True
                and artifact.get("notifications") == notifications
                and artifact.get("all_silenced_events_audited") is (len(audit) == len(suppressed))
                and (
                    len(audit) == 0 if variant == "negative"
                    else len(audit) == len(suppressed) and all(row.get("action") == "SILENCED" for row in audit)
                )
            )
    elif number == 568:
        available = artifact.get("datasource_available")
        invalid = not available
        ok = (
            artifact.get("configuration_valid") is (not invalid)
            and artifact.get("activation_attempted") is True
            and artifact.get("activated") is (not invalid)
            and artifact.get("rejected_before_activation") is invalid
            and artifact.get("validation_error") == ("DATASOURCE_NOT_AVAILABLE" if invalid else None)
            and invalid is (variant != "boundary")
            and (artifact.get("datasource") == "metrics-fixture" if variant == "boundary" else artifact.get("datasource") in {None, "unknown-datasource"})
        )
    return {"ok": bool(ok), "method": "independent recomputation of source-defined SLI, SLO, error budget and alert semantics"}
