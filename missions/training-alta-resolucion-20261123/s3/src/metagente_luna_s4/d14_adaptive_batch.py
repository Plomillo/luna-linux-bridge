"""Typed, source-bound D14 adaptive meta-learning plans INF-0671..0680."""
from __future__ import annotations

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": capability,
        "arguments": {"case_id": f"MGL5-INF-{number:04d}", "variant": "normal", "fixture": {"seed": number}},
        "fixture_provenance": f"PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; INF-{number:04d}; deterministic synthetic adaptive-selection fixture",
    }
    for number, capability in (
        (671, "adaptive_learning_rate"),
        (672, "adaptive_exploration"),
        (673, "adaptive_exploitation"),
        (674, "adaptive_bandit"),
        (675, "adaptive_regime_shift"),
        (676, "adaptive_meta_policy"),
        (677, "adaptive_improvement_attribution"),
        (678, "adaptive_feature_ablation"),
        (679, "adaptive_selector_ablation"),
        (680, "adaptive_corrupt_selector"),
    )
]
