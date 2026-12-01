"""Independent mathematical oracle for source-bound D13 INF-0641..0650."""
from __future__ import annotations

import hashlib
import json
import math
import random
import re


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _reference_lorenz(initial: tuple[float, float, float], dt: float, steps: int) -> tuple[float, float, float]:
    sigma, rho, beta = 10.0, 28.0, 8.0 / 3.0

    def f(p: tuple[float, float, float]) -> tuple[float, float, float]:
        x, y, z = p
        return (sigma * (y - x), x * (rho - z) - y, x * y - beta * z)

    result = initial
    for _ in range(steps):
        k1 = f(result)
        k2 = f(tuple(result[i] + dt * k1[i] / 2 for i in range(3)))
        k3 = f(tuple(result[i] + dt * k2[i] / 2 for i in range(3)))
        k4 = f(tuple(result[i] + dt * k3[i] for i in range(3)))
        result = tuple(result[i] + dt * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) / 6 for i in range(3))
    return result


def d13_science_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not re.fullmatch(r"MGL5-INF-064[1-9]|MGL5-INF-0650", case_id):
        return {"ok": False, "method": "source case binding"}
    number = int(case_id[-4:])
    if (variant not in {"normal", "negative", "boundary"}
            or not isinstance(fixture, dict) or fixture.get("seed") != number
            or observed.get("case_id") != case_id or observed.get("variant") != variant
            or observed.get("seed") != number):
        return {"ok": False, "method": "fixture and observation binding"}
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
    payload = _canonical(artifact)
    if (observed.get("artifact_bytes") != len(payload)
            or observed.get("artifact_sha256") != hashlib.sha256(payload).hexdigest()):
        return {"ok": False, "method": "artifact digest recomputation"}

    ok = False
    if number == 641:
        if variant == "negative":
            ok = artifact.get("input_rejected") is True and artifact.get("rejection_reason") == "STEP_MUST_BE_POSITIVE" and artifact.get("step") == -0.001 and artifact.get("final_state") is None
        else:
            steps = 100 if variant == "boundary" else 2000
            expected = _reference_lorenz((1.0, 1.0, 1.0), 0.001, steps)
            actual = artifact.get("final_state")
            ok = (
                artifact.get("input_rejected") is False
                and artifact.get("initial") == [1.0, 1.0, 1.0]
                and artifact.get("step") == 0.001
                and artifact.get("steps") == steps
                and isinstance(actual, list) and len(actual) == 3
                and all(math.isfinite(value) for value in actual)
                and all(math.isclose(actual[i], expected[i], rel_tol=1e-12, abs_tol=1e-12) for i in range(3))
                and artifact.get("finite") is True
                and artifact.get("sensitivity_context_recorded") is True
            )
    elif number == 642:
        if variant == "negative":
            ok = artifact.get("input_rejected") is True and artifact.get("rejection_reason") == "STEP_MUST_BE_POSITIVE" and artifact.get("step") == -0.005
        else:
            steps, dt = 6000, 0.005
            initial_delta = 0.0 if variant == "boundary" else 1e-8
            base = _reference_lorenz((1.0, 1.0, 1.0), dt, steps)
            perturbed = _reference_lorenz((1.0 + initial_delta, 1.0, 1.0), dt, steps)
            expected_distance = math.dist(base, perturbed)
            distance = artifact.get("final_distance")
            ok = (
                artifact.get("input_rejected") is False
                and artifact.get("steps") == steps
                and artifact.get("step") == dt
                and artifact.get("initial_perturbation") == initial_delta
                and all(math.isclose(artifact.get("base_final", [math.nan] * 3)[i], base[i], rel_tol=1e-12, abs_tol=1e-12) for i in range(3))
                and all(math.isclose(artifact.get("perturbed_final", [math.nan] * 3)[i], perturbed[i], rel_tol=1e-12, abs_tol=1e-12) for i in range(3))
                and isinstance(distance, (int, float))
                and math.isclose(distance, expected_distance, rel_tol=1e-12, abs_tol=1e-12)
                and artifact.get("sensitivity_observed") is (distance > initial_delta * 2 if initial_delta else distance == 0.0)
                and artifact.get("numerical_error_not_conflated") is True
            )
    elif number == 643:
        initial = [0.0, 0.0] if variant == "boundary" else [8.0, -6.0]
        rate = 1.1 if variant == "negative" else 0.25
        final = artifact.get("final")
        if isinstance(final, list) and len(final) == 2:
            expected_loss = 0.5 * ((final[0] - 3.0) ** 2 + 2.0 * (final[1] + 1.0) ** 2)
            converged = math.dist(final, [3.0, -1.0]) < 1e-5
            initial_loss = 0.5 * ((initial[0] - 3.0) ** 2 + 2.0 * (initial[1] + 1.0) ** 2)
            ok = (
                artifact.get("initial") == initial
                and math.isclose(artifact.get("initial_loss", math.nan), initial_loss, rel_tol=1e-12, abs_tol=1e-12)
                and artifact.get("learning_rate") == rate
                and artifact.get("steps") == 100
                and math.isclose(artifact.get("final_loss", math.nan), expected_loss, rel_tol=1e-12, abs_tol=1e-12)
                and artifact.get("analytic_minimum") == [3.0, -1.0]
                and artifact.get("minimum_value") == 0.0
                and artifact.get("converged") is converged
                and artifact.get("diverged") is (not converged)
                and (converged if variant != "negative" else not converged)
            )
    elif number == 644:
        initial = 0.0 if variant == "boundary" else (-1.8 if variant == "negative" else 1.8)
        rate = 1.0 if variant == "negative" else 0.01
        final = artifact.get("final")
        diverged = final is None or not math.isfinite(final) or abs(final) > 1e6
        if not diverged:
            derivative = 4.0 * final**3 - 4.0 * final
            curvature = 12.0 * final**2 - 4.0
            is_minimum = abs(derivative) < 1e-5 and curvature > 0
            ok = (
                artifact.get("initial") == initial
                and artifact.get("rate") == rate
                and artifact.get("initialization_recorded") is True
                and artifact.get("global_optimum_claimed") is False
                and artifact.get("local_minimum") is is_minimum
                and artifact.get("curvature") == curvature
                and is_minimum is (variant != "boundary")
            )
        else:
            ok = variant == "negative" and artifact.get("diverged") is True and artifact.get("global_optimum_claimed") is False
    elif number == 645:
        analytic = artifact.get("analytic_gradient", [])
        numeric = artifact.get("finite_difference_gradient", [])
        if len(analytic) == len(numeric) == 2:
            errors = [abs(a - n) / max(1.0, abs(a)) for a, n in zip(analytic, numeric)]
            ok = (
                artifact.get("point") == [1.25, -0.5]
                and artifact.get("epsilon") == 1e-6
                and all(math.isclose(analytic[i], [1.0, 1.75][i], rel_tol=1e-12, abs_tol=1e-12) for i in range(2))
                and all(math.isclose(artifact["relative_errors"][i], errors[i], rel_tol=1e-9, abs_tol=1e-12) for i in range(2))
                and artifact.get("max_relative_error") == max(errors)
                and artifact.get("within_tolerance") is (max(errors) <= 1e-7)
                and (max(errors) > 1e-7 if variant == "negative" else max(errors) <= 1e-7)
            )
    elif number == 646:
        analytic = artifact.get("analytic_gradient", [])
        numeric = artifact.get("finite_difference_gradient", [])
        if len(analytic) == len(numeric) == 4:
            errors = [abs(a - n) / max(1.0, abs(a)) for a, n in zip(analytic, numeric)]
            ok = (
                artifact.get("architecture") == "tanh-linear-two-layer-scalar"
                and artifact.get("parameters") == [0.8, -0.1, 1.2, 0.05]
                and all(math.isclose(artifact["relative_errors"][i], errors[i], rel_tol=1e-8, abs_tol=1e-12) for i in range(4))
                and artifact.get("max_relative_error") == max(errors)
                and artifact.get("within_tolerance") is (max(errors) <= 1e-7)
                and (max(errors) > 1e-7 if variant == "negative" else max(errors) <= 1e-7)
            )
    elif number == 647:
        steps = 1 if variant == "boundary" else 100
        state = [100.0, 0.0, 0.0]
        totals = []
        for _ in range(steps):
            flow_ab = state[0] * 0.1
            flow_bc = state[1] * 0.05
            state[0] -= flow_ab
            state[1] += flow_ab - flow_bc - (0.01 if variant == "negative" else 0.0)
            state[2] += flow_bc
            totals.append(sum(state))
        ok = (
            artifact.get("initial_mass") == 100.0
            and artifact.get("steps") == steps
            and all(math.isclose(artifact.get("final_state", [math.nan] * 3)[i], state[i], rel_tol=1e-12, abs_tol=1e-12) for i in range(3))
            and math.isclose(artifact.get("final_mass", math.nan), sum(state), abs_tol=1e-10)
            and math.isclose(artifact.get("max_mass_drift", math.nan), max(abs(value - 100.0) for value in totals), abs_tol=1e-12)
            and artifact.get("mass_violation_detected") is (variant == "negative")
            and artifact.get("closed_system") is (variant != "negative")
            and (artifact.get("max_mass_drift", 0.0) > 1e-10 if variant == "negative" else artifact.get("max_mass_drift", 1.0) <= 1e-10)
        )
    elif number == 648:
        step = 0.0 if variant == "boundary" else 2.01 if variant == "negative" else 0.05
        q, p = 1.0, 0.0
        energies = []
        for _ in range(1000):
            p -= step * q
            q += step * p
            energies.append(0.5 * (q * q + p * p))
        maximum_drift = max(abs(value - 0.5) for value in energies)
        relative_final = abs(energies[-1] - 0.5) / 0.5
        bounded = relative_final <= 0.1
        ok = (
            artifact.get("method") == "symplectic-euler"
            and artifact.get("step") == step
            and artifact.get("steps") == 1000
            and math.isclose(artifact.get("final_energy", math.nan), energies[-1], rel_tol=1e-12, abs_tol=1e-12)
            and math.isclose(artifact.get("max_energy_drift", math.nan), maximum_drift, rel_tol=1e-12, abs_tol=1e-12)
            and math.isclose(artifact.get("relative_final_drift", math.nan), relative_final, rel_tol=1e-12, abs_tol=1e-12)
            and artifact.get("bounded_drift") is bounded
            and artifact.get("method_appropriate") is True
            and artifact.get("energy_derivative_measured") is True
            and bounded is (variant != "negative")
        )
    elif number == 649:
        seed = 0 if variant == "boundary" else number if variant == "normal" else number + 1
        second_seed = seed + 1 if variant == "negative" else seed
        first_rng, second_rng, other_rng = random.Random(seed), random.Random(second_seed), random.Random(seed + 1)
        first = [first_rng.random() for _ in range(100)]
        second = [second_rng.random() for _ in range(100)]
        other = [other_rng.random() for _ in range(100)]
        ok = (
            artifact.get("seed") == seed
            and artifact.get("first") == first
            and artifact.get("second") == second
            and artifact.get("same_seed_identical") is (variant != "negative")
            and artifact.get("different_seed_differs") is True
            and first != other
            and artifact.get("sample_sha256") == hashlib.sha256(_canonical(first)).hexdigest()
            and artifact.get("second_run_seed") == (seed + 1 if variant == "negative" else seed)
        )
    else:
        raw = [
            {"x": 0, "y": 1},
            {"x": 1, "y": 3},
            {"x": 2, "y": 5},
        ]
        if variant == "boundary":
            raw = [{"x": 0, "y": 1}]
        transformed = [{"x": row["x"], "normalized_y": row["y"] / 2.0} for row in raw]
        raw_hash = hashlib.sha256(_canonical(raw)).hexdigest()
        transform_hash = hashlib.sha256(_canonical(transformed)).hexdigest()
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">'
            + "".join(
                f'<circle cx="{10 + int(row["x"]) * 40}" cy="{60 - int(row["normalized_y"] * 10)}" r="3"/>'
                for row in transformed
            )
            + "</svg>"
        ).encode("utf-8")
        ok = (
            artifact.get("raw_sha256") == raw_hash
            and artifact.get("expected_transformed_sha256") == transform_hash
            and artifact.get("row_count") == len(raw)
            and artifact.get("lineage") == ["raw.json", "transformed.json", "figure.svg", "conclusion.json"]
            and artifact.get("figure_svg_valid") is True
            and artifact.get("figure_sha256") == hashlib.sha256(svg).hexdigest()
            and artifact.get("conclusion", {}).get("source_hash") == raw_hash
            and artifact.get("conclusion", {}).get("transformed_hash") == transform_hash
            and artifact.get("conclusion", {}).get("figure_hash") == hashlib.sha256(svg).hexdigest()
            and artifact.get("tampering_detected") is (variant == "negative")
            and artifact.get("reproducible_chain") is (variant != "negative")
        )
    return {"ok": bool(ok), "method": "independent recomputation of numerical, conservation, reproducibility and provenance invariants"}


def _bound_case_oracle(case_id: str, arguments: dict, observed: dict) -> dict:
    if arguments.get("case_id") != case_id:
        return {"ok": False, "method": "capability-to-source-case binding"}
    return d13_science_oracle(arguments, observed)


def lorenz_system_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0641", arguments, observed)


def lorenz_sensitivity_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0642", arguments, observed)


def convex_quadratic_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0643", arguments, observed)


def nonconvex_landscape_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0644", arguments, observed)


def gradient_compare_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0645", arguments, observed)


def gradient_network_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0646", arguments, observed)


def mass_conservation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0647", arguments, observed)


def energy_conservation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0648", arguments, observed)


def seed_reproducibility_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0649", arguments, observed)


def scientific_audit_oracle(arguments: dict, observed: dict) -> dict:
    return _bound_case_oracle("MGL5-INF-0650", arguments, observed)
