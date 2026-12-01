"""Typed normal plans for D13 scientific computing INF-0641..0650."""
from __future__ import annotations

CASES = [
    {
        "case_id": "MGL5-INF-0641",
        "capability_id": "lorenz_system",
        "arguments": {
            "case_id": "MGL5-INF-0641",
            "variant": "normal",
            "fixture": {"seed": 641},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0641; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0642",
        "capability_id": "lorenz_sensitivity",
        "arguments": {
            "case_id": "MGL5-INF-0642",
            "variant": "normal",
            "fixture": {"seed": 642},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0642; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0643",
        "capability_id": "convex_quadratic",
        "arguments": {
            "case_id": "MGL5-INF-0643",
            "variant": "normal",
            "fixture": {"seed": 643},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0643; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0644",
        "capability_id": "nonconvex_landscape",
        "arguments": {
            "case_id": "MGL5-INF-0644",
            "variant": "normal",
            "fixture": {"seed": 644},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0644; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0645",
        "capability_id": "gradient_compare",
        "arguments": {
            "case_id": "MGL5-INF-0645",
            "variant": "normal",
            "fixture": {"seed": 645},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0645; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0646",
        "capability_id": "gradient_network_check",
        "arguments": {
            "case_id": "MGL5-INF-0646",
            "variant": "normal",
            "fixture": {"seed": 646},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0646; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0647",
        "capability_id": "mass_conservation",
        "arguments": {
            "case_id": "MGL5-INF-0647",
            "variant": "normal",
            "fixture": {"seed": 647},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0647; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0648",
        "capability_id": "energy_conservation",
        "arguments": {
            "case_id": "MGL5-INF-0648",
            "variant": "normal",
            "fixture": {"seed": 648},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0648; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0649",
        "capability_id": "seed_reproducibility",
        "arguments": {
            "case_id": "MGL5-INF-0649",
            "variant": "normal",
            "fixture": {"seed": 649},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0649; frozen deterministic scientific fixture"
        ),
    },
    {
        "case_id": "MGL5-INF-0650",
        "capability_id": "scientific_audit",
        "arguments": {
            "case_id": "MGL5-INF-0650",
            "variant": "normal",
            "fixture": {"seed": 650},
        },
        "fixture_provenance": (
            "PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt; "
            "INF-0650; frozen deterministic scientific fixture"
        ),
    },
]
