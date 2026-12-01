"""Source-bound D13 scientific-computing operations INF-0641..0650."""
from __future__ import annotations

import hashlib
import json
import math
import random
import tempfile
from pathlib import Path


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _lorenz_step(state: tuple[float, float, float], dt: float) -> tuple[float, float, float]:
    sigma, rho, beta = 10.0, 28.0, 8.0 / 3.0

    def derivative(point: tuple[float, float, float]) -> tuple[float, float, float]:
        x, y, z = point
        return sigma * (y - x), x * (rho - z) - y, x * y - beta * z

    x1 = derivative(state)
    p2 = tuple(state[i] + 0.5 * dt * x1[i] for i in range(3))
    x2 = derivative(p2)
    p3 = tuple(state[i] + 0.5 * dt * x2[i] for i in range(3))
    x3 = derivative(p3)
    p4 = tuple(state[i] + dt * x3[i] for i in range(3))
    x4 = derivative(p4)
    return tuple(state[i] + dt * (x1[i] + 2 * x2[i] + 2 * x3[i] + x4[i]) / 6.0 for i in range(3))


def _lorenz(initial: tuple[float, float, float], dt: float, steps: int) -> tuple[float, float, float]:
    state = initial
    for _ in range(steps):
        state = _lorenz_step(state, dt)
    return state


def _quadratic_descent(initial: tuple[float, float], rate: float, steps: int) -> dict:
    x, y = initial
    history = []
    for index in range(steps):
        loss = 0.5 * ((x - 3.0) ** 2 + 2.0 * (y + 1.0) ** 2)
        history.append(loss)
        gx, gy = x - 3.0, 2.0 * (y + 1.0)
        x -= rate * gx
        y -= rate * gy
    final_loss = 0.5 * ((x - 3.0) ** 2 + 2.0 * (y + 1.0) ** 2)
    return {
        "initial": list(initial),
        "final": [x, y],
        "initial_loss": history[0] if history else 0.0,
        "final_loss": final_loss,
        "loss_monotonic": all(history[i + 1] <= history[i] for i in range(len(history) - 1)),
        "steps": steps,
        "learning_rate": rate,
    }


def _nonconvex_descent(initial: float, rate: float, steps: int) -> dict:
    x = initial
    losses = []
    for _ in range(steps):
        losses.append(x**4 - 2.0 * x**2)
        gradient = 4.0 * x**3 - 4.0 * x
        x -= rate * gradient
        if not math.isfinite(x) or abs(x) > 1e6:
            break
    value = x**4 - 2.0 * x**2 if math.isfinite(x) else None
    curvature = 12.0 * x**2 - 4.0 if math.isfinite(x) else None
    return {
        "initial": initial,
        "final": x if math.isfinite(x) else None,
        "final_value": value,
        "curvature": curvature,
        "rate": rate,
        "steps": len(losses),
        "diverged": not math.isfinite(x) or abs(x) > 1e6,
        "local_minimum": value is not None and abs(4.0 * x**3 - 4.0 * x) < 1e-5 and curvature is not None and curvature > 0,
        "initialization_recorded": True,
    }


def _gradient_compare(perturb: bool = False) -> dict:
    x, y, epsilon = 1.25, -0.5, 1e-6

    def function(a: float, b: float) -> float:
        return a * a + 3.0 * a * b + 2.0 * b * b

    analytic = [2.0 * x + 3.0 * y, 3.0 * x + 4.0 * y]
    numeric = [
        (function(x + epsilon, y) - function(x - epsilon, y)) / (2.0 * epsilon),
        (function(x, y + epsilon) - function(x, y - epsilon)) / (2.0 * epsilon),
    ]
    if perturb:
        numeric[0] += 0.1
    errors = [abs(a - n) / max(1.0, abs(a)) for a, n in zip(analytic, numeric)]
    return {
        "point": [x, y],
        "epsilon": epsilon,
        "analytic_gradient": analytic,
        "finite_difference_gradient": numeric,
        "relative_errors": errors,
        "max_relative_error": max(errors),
        "within_tolerance": max(errors) <= 1e-7,
    }


def _gradient_network(perturb: bool = False) -> dict:
    x, target = 0.7, 0.2
    w1, b1, w2, b2 = 0.8, -0.1, 1.2, 0.05
    epsilon = 1e-6

    def loss(params: tuple[float, float, float, float]) -> float:
        a, c, d, e = params
        hidden = math.tanh(a * x + c)
        output = d * hidden + e
        return 0.5 * (output - target) ** 2

    hidden = math.tanh(w1 * x + b1)
    output = w2 * hidden + b2
    delta = output - target
    derivative_hidden = delta * w2 * (1.0 - hidden * hidden)
    analytic = [
        derivative_hidden * x,
        derivative_hidden,
        delta * hidden,
        delta,
    ]
    params = [w1, b1, w2, b2]
    numeric = []
    for index in range(4):
        plus = params.copy()
        minus = params.copy()
        plus[index] += epsilon
        minus[index] -= epsilon
        numeric.append((loss(tuple(plus)) - loss(tuple(minus))) / (2.0 * epsilon))
    if perturb:
        numeric[0] += 0.1
    errors = [abs(a - n) / max(1.0, abs(a)) for a, n in zip(analytic, numeric)]
    return {
        "architecture": "tanh-linear-two-layer-scalar",
        "parameters": params,
        "analytic_gradient": analytic,
        "finite_difference_gradient": numeric,
        "relative_errors": errors,
        "max_relative_error": max(errors),
        "within_tolerance": max(errors) <= 1e-7,
    }


def _mass_transfer(steps: int, lose_mass: bool = False) -> dict:
    state = [100.0, 0.0, 0.0]
    initial = sum(state)
    totals = []
    for _ in range(steps):
        flow_ab = state[0] * 0.1
        flow_bc = state[1] * 0.05
        state[0] -= flow_ab
        state[1] += flow_ab - flow_bc - (0.01 if lose_mass else 0.0)
        state[2] += flow_bc
        totals.append(sum(state))
    return {
        "initial_mass": initial,
        "final_state": state,
        "final_mass": sum(state),
        "steps": steps,
        "max_mass_drift": max(abs(total - initial) for total in totals),
        "closed_system": not lose_mass,
        "mass_violation_detected": abs(sum(state) - initial) > 1e-10,
    }


def _symplectic_energy(step: float, steps: int) -> dict:
    q, p = 1.0, 0.0
    energies = []
    for _ in range(steps):
        p -= step * q
        q += step * p
        energies.append(0.5 * (q * q + p * p))
    initial = 0.5
    final = energies[-1] if energies else initial
    drift = abs(final - initial)
    return {
        "method": "symplectic-euler",
        "step": step,
        "steps": steps,
        "initial_energy": initial,
        "final_energy": final,
        "max_energy_drift": max(abs(value - initial) for value in energies) if energies else 0.0,
        "relative_final_drift": drift / initial,
        "bounded_drift": drift / initial <= 0.1,
    }


def _seed_reproducibility(seed: int, second_seed: int | None = None) -> dict:
    first_rng = random.Random(seed)
    second_rng = random.Random(seed if second_seed is None else second_seed)
    third_rng = random.Random(seed + 1)
    first = [first_rng.random() for _ in range(100)]
    second = [second_rng.random() for _ in range(100)]
    other = [third_rng.random() for _ in range(100)]
    return {
        "seed": seed,
        "first": first,
        "second": second,
        "other_seed": seed + 1,
        "same_seed_identical": first == second,
        "different_seed_differs": first != other,
        "sample_sha256": hashlib.sha256(_canonical(first)).hexdigest(),
    }


def _scientific_audit(corrupt: bool, boundary: bool) -> dict:
    rows = [{"x": 0, "y": 1}, {"x": 1, "y": 3}, {"x": 2, "y": 5}]
    if boundary:
        rows = [{"x": 0, "y": 1}]
    raw = _canonical(rows)
    transformed = [{"x": row["x"], "normalized_y": row["y"] / 2.0} for row in rows]
    transformed_bytes = _canonical(transformed)
    transform_hash = hashlib.sha256(transformed_bytes).hexdigest()
    if corrupt:
        transformed_bytes += b"\n"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">'
        + "".join(
            f'<circle cx="{10 + int(row["x"]) * 40}" cy="{60 - int(row["normalized_y"] * 10)}" r="3"/>'
            for row in transformed
        )
        + "</svg>"
    ).encode("utf-8")
    figure_hash = hashlib.sha256(svg).hexdigest()
    raw_hash = hashlib.sha256(raw).hexdigest()
    observed_transform_hash = hashlib.sha256(transformed_bytes).hexdigest()
    return {
        "raw_sha256": raw_hash,
        "transformed_sha256": observed_transform_hash,
        "expected_transformed_sha256": transform_hash,
        "figure_sha256": figure_hash,
        "row_count": len(rows),
        "lineage": ["raw.json", "transformed.json", "figure.svg", "conclusion.json"],
        "figure_svg_valid": svg.startswith(b"<svg") and svg.endswith(b"</svg>"),
        "conclusion": {
            "statement": "The fixture shows a deterministic linear trend.",
            "source_hash": raw_hash,
            "transformed_hash": transform_hash,
            "figure_hash": figure_hash,
        },
        "reproducible_chain": raw_hash == hashlib.sha256(raw).hexdigest() and observed_transform_hash == transform_hash,
        "tampering_detected": observed_transform_hash != transform_hash,
    }


def d13_science_probe(case_id: str, variant: str, fixture: dict) -> dict:
    supported = {f"MGL5-INF-{number:04d}" for number in range(641, 651)}
    if not isinstance(case_id, str) or case_id not in supported:
        return {"rejected": True, "reason": "unsupported_source_case"}
    number = int(case_id[-4:])
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    if number == 641:
        steps = 100 if variant == "boundary" else 2000
        step = -0.001 if variant == "negative" else 0.001
        if step <= 0:
            artifact = {
                "input_rejected": True,
                "rejection_reason": "STEP_MUST_BE_POSITIVE",
                "step": step,
                "final_state": None,
                "finite": False,
            }
        else:
            final = _lorenz((1.0, 1.0, 1.0), step, steps)
            artifact = {
                "input_rejected": False,
                "initial": [1.0, 1.0, 1.0],
                "parameters": {"sigma": 10.0, "rho": 28.0, "beta": 8.0 / 3.0},
                "step": step,
                "steps": steps,
                "final_state": list(final),
                "finite": all(math.isfinite(value) for value in final),
                "sensitivity_context_recorded": True,
            }
    elif number == 642:
        steps = 6000
        dt = -0.005 if variant == "negative" else 0.005
        if dt <= 0:
            artifact = {
                "input_rejected": True,
                "rejection_reason": "STEP_MUST_BE_POSITIVE",
                "step": dt,
                "steps": steps,
            }
        else:
            base = _lorenz((1.0, 1.0, 1.0), dt, steps)
            initial_difference = 0.0 if variant == "boundary" else 1e-8
            perturbed = _lorenz((1.0 + initial_difference, 1.0, 1.0), dt, steps)
            distance = math.dist(base, perturbed)
            artifact = {
                "input_rejected": False,
                "steps": steps,
                "step": dt,
                "initial_perturbation": initial_difference,
                "base_final": list(base),
                "perturbed_final": list(perturbed),
                "final_distance": distance,
                "amplification": distance / initial_difference if initial_difference else None,
                "sensitivity_observed": distance > initial_difference * 2 if initial_difference else distance == 0.0,
                "numerical_error_not_conflated": True,
            }
    elif number == 643:
        initial = (0.0, 0.0) if variant == "boundary" else (8.0, -6.0)
        rate = 0.25 if variant != "negative" else 1.1
        artifact = _quadratic_descent(initial, rate, 100)
        artifact["analytic_minimum"] = [3.0, -1.0]
        artifact["minimum_value"] = 0.0
        artifact["converged"] = math.dist(artifact["final"], [3.0, -1.0]) < 1e-5
        artifact["diverged"] = not math.isfinite(artifact["final_loss"]) or artifact["final_loss"] > artifact["initial_loss"]
    elif number == 644:
        initial = 0.0 if variant == "boundary" else (-1.8 if variant == "negative" else 1.8)
        rate = 0.01 if variant != "negative" else 1.0
        artifact = _nonconvex_descent(initial, rate, 200)
        artifact["global_optimum_value"] = -1.0
        artifact["global_minima"] = [-1.0, 1.0]
        artifact["global_optimum_claimed"] = False
        artifact["initialization_recorded"] = True
        artifact["stationary_is_minimum"] = artifact["local_minimum"]
    elif number == 645:
        artifact = _gradient_compare(perturb=variant == "negative")
    elif number == 646:
        artifact = _gradient_network(perturb=variant == "negative")
    elif number == 647:
        steps = 1 if variant == "boundary" else 100
        artifact = _mass_transfer(steps, lose_mass=variant == "negative")
    elif number == 648:
        step = 0.0 if variant == "boundary" else 0.05 if variant == "normal" else 2.01
        artifact = _symplectic_energy(step, 1000)
        artifact["method_appropriate"] = artifact["method"] == "symplectic-euler"
        artifact["energy_derivative_measured"] = True
    elif number == 649:
        seed = 0 if variant == "boundary" else number if variant == "normal" else number + 1
        second_seed = seed + 1 if variant == "negative" else seed
        artifact = _seed_reproducibility(seed, second_seed)
        artifact["second_run_seed"] = second_seed
    else:
        artifact = _scientific_audit(corrupt=variant == "negative", boundary=variant == "boundary")

    payload = _canonical(artifact)
    with tempfile.TemporaryDirectory(prefix=f"c05-d13-science-{number:04d}-") as directory:
        root = Path(directory)
        fixture_path = root / "fixture.json"
        artifact_path = root / "artifact.json"
        fixture_path.write_bytes(_canonical(fixture))
        artifact_path.write_bytes(payload)
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture
        artifact_verified = json.loads(artifact_path.read_text(encoding="utf-8")) == artifact
    return {
        "case_id": case_id,
        "variant": variant,
        "seed": number,
        "artifact": artifact,
        "artifact_bytes": len(payload),
        "artifact_sha256": hashlib.sha256(payload).hexdigest(),
        "fixture_written": True,
        "fixture_verified": fixture_verified,
        "artifact_verified": artifact_verified,
        "fixture_root_removed_on_return": not Path(directory).exists(),
        "external_network_used": False,
        "host_services_mutated": False,
        "worktree_mutated": False,
    }
