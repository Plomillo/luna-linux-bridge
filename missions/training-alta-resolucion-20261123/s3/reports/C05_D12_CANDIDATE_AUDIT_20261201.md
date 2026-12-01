# D12 observability/resilience candidate audit — 2026-12-01

## Scope and provenance

Candidate source IDs: `MGL5-INF-0551..0600` (50 cases). The batch source hash is `f67c32d898be78e73ba1acac050349baef9c1fb6adeb59fef15e53821b88daf`.

The current `d12_observability_exec.py` is a deterministic synthetic model: it derives expected values from `variant` and `case_id`, does not invoke observability backends, container resource limits, schedulers, service meshes, exporters, dashboards, real workers, or failure-injection systems. The source protocol explicitly says simulation does not equal execution. Its oracle can check model consistency, but that is not evidence the named target behavior occurred.

## Coverage disposition

- Source-defined: 50/50.
- Normal plan compiled: 0/50.
- Registered capability: 0/50.
- Negative controls materialized: 0/50.
- Boundary controls materialized: 0/50.
- Ready for population execution: 0/50.
- Current coverage blockers: `NORMAL_EXECUTION_SPEC_MISSING`, `NEGATIVE_CONTROL_MISSING`, `BOUNDARY_CONTROL_MISSING`.
- TEO dossier artifact from run `46678963204`: 50 dossiers; execution status BLOCKED=50; validation NOT_RUN=50; human review required=50.

These counts must remain separate from the 501/1,000 readiness inventory for the rest of the current candidate and from any prior hosted population.

## Code defects fixed in candidate branch

1. Fixture lifecycle: create a JSON fixture in a TemporaryDirectory, read it back and verify; report removal only after exiting the context.
2. Independent oracle: require fixture written/verified/removed; check synthetic-secret and external-effect flags; recompute output digest.
3. INF-0570: independently check limit threshold and `allocation_blocked_before_overrun` for normal/negative/boundary variants.
4. INF-0600: report the explicit SLO target and independently validate observed SLO value and met/not-met result.
5. Removed redundant branches and unused imports/variables identified by Ruff.

Tests added in `test_d12_observability_candidate.py` exercise 50 IDs × normal (3 repeats), negative and boundary variants, independent oracle consistency, deterministic output, temp cleanup, invalid IDs/variants/seeds, and assert that the coverage matrix does **not** promote these candidates.

## Not yet validated

- The new candidate test suite has not run locally (DNS prevents repository clone).
- CI is pending on the latest branch commit.
- No hosted restricted execution, artifact evidence, or independent evidence validation exists for this D12 candidate.
- This report does not claim these 50 source cases are implemented, executed, or approved.

## Materialization gate

Before any D12 plan is counted: source-specific operation must be mapped to an actual target/test harness; normal input and deterministic fixture frozen; capability registered with strict schema; negative and boundary controls separately authored; primary and independent oracle both validate semantic outputs; tests and restricted execution must produce evidence. Where a real backend is unavailable, retain BLOCKED rather than replace target behavior with a model.
