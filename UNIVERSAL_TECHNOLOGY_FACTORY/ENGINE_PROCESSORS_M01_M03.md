# UF Functional Processor Slice — M01–M03

## Scope

This slice adds bounded, deterministic processors for the first three engines. It is an initial functional implementation, not a claim of general intelligence or production-grade domain coverage.

| Engine | Implemented behavior | Explicit limitation |
|---|---|---|
| M01 — Semantic interpretation | Unicode NFC normalization, whitespace normalization, clause segmentation, heuristic flags for underspecified qualifiers, explicit assumptions | No semantic model, external context retrieval, intent completion, or guarantee of ambiguity detection |
| M02 — Architecture and planning | Deterministic objective decomposition, baseline layer outline, conversion of declared constraints into unverified acceptance gates | No architecture synthesis, sizing, design optimization, or gate verification |
| M03 — Dependency management | Component inventory, duplicate/unknown dependency rejection, deterministic topological ordering, cycle detection, exact-match capability checks | No package-manager resolution, version-range solver, downloads, installation, or runtime compatibility proof |

## API

From the repository root:

```python
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_processors import process_engine

semantic = process_engine("M01", {"request": "Build a utility soon."})
plan = process_engine("M02", {
    "objective": "Design API. Add tests.",
    "constraints": ["No network access", "Must be reproducible"],
})
dependencies = process_engine("M03", {
    "components": [
        {"id": "application", "depends_on": ["library"]},
        {"id": "library", "provides": {"runtime": "python-3.12"}},
    ],
})
```

M03 component records require a unique non-empty `id`. Optional `depends_on` is an array of component IDs. Optional `provides` and `requires` are capability-to-value objects; a requirement is satisfied only by an exact value match from a declared provider. The processor reports unsatisfied requirements instead of silently resolving them.

## Safety and lifecycle

- `process_engine` accepts only M01, M02 and M03. M04–M27 are rejected until their own processors exist.
- Inputs are validated before processing; malformed dependency graphs fail closed.
- M02 gates are emitted as `NOT_VERIFIED`; producing a plan does not prove compliance.
- No command, package, network operation, build, deployment or external tool is executed.
- The three processors remain `NOT_CERTIFIED`. Their implementation status is explicitly limited and does not propagate to any other engine.

## Tests

`tests/test_engine_processors.py` covers normalization and ambiguity heuristics, planning decomposition, constraint gates, dependency ordering, duplicate and unknown dependencies, cycle detection, capability matching, and rejection of unimplemented engines.
