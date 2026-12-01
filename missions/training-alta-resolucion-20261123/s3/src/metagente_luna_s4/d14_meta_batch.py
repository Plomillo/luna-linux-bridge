"""Typed, source-bound normal plans for D14 meta-learning INF-0661..0670."""
from __future__ import annotations

CASES = [
    {
        "case_id": "MGL5-INF-0661",
        "capability_id": "meta_dataset_provenance",
        "arguments": {
            "case_id": "MGL5-INF-0661",
            "variant": "normal",
            "fixture": {"seed": 661},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0661; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0662",
        "capability_id": "meta_feature_profile",
        "arguments": {
            "case_id": "MGL5-INF-0662",
            "variant": "normal",
            "fixture": {"seed": 662},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0662; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0663",
        "capability_id": "bias_coverage_guard",
        "arguments": {
            "case_id": "MGL5-INF-0663",
            "variant": "normal",
            "fixture": {"seed": 663},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0663; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0664",
        "capability_id": "family_holdout_overfit",
        "arguments": {
            "case_id": "MGL5-INF-0664",
            "variant": "normal",
            "fixture": {"seed": 664},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0664; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0665",
        "capability_id": "few_shot_holdout",
        "arguments": {
            "case_id": "MGL5-INF-0665",
            "variant": "normal",
            "fixture": {"seed": 665},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0665; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0666",
        "capability_id": "unlabeled_domain_adapt",
        "arguments": {
            "case_id": "MGL5-INF-0666",
            "variant": "normal",
            "fixture": {"seed": 666},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0666; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0667",
        "capability_id": "ood_shift_detector",
        "arguments": {
            "case_id": "MGL5-INF-0667",
            "variant": "normal",
            "fixture": {"seed": 667},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0667; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0668",
        "capability_id": "objective_reweight",
        "arguments": {
            "case_id": "MGL5-INF-0668",
            "variant": "normal",
            "fixture": {"seed": 668},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0668; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0669",
        "capability_id": "pareto_frontier",
        "arguments": {
            "case_id": "MGL5-INF-0669",
            "variant": "normal",
            "fixture": {"seed": 669},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0669; fixed source-specific meta-learning fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0670",
        "capability_id": "hard_memory_budget",
        "arguments": {
            "case_id": "MGL5-INF-0670",
            "variant": "normal",
            "fixture": {"seed": 670},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0670; fixed source-specific meta-learning fixture"
        ),
    },
]
