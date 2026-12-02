"""Source-bound orchestration plans for the explicit D11 cases 0501, 0504, 0506, 0507, 0508 and 0511."""
from __future__ import annotations

CASES = [
    {"case_id":"MGL5-INF-0501","capability_id":"d11_orchestration_probe","arguments":{"case_id":"MGL5-INF-0501","variant":"normal","fixture":{"seed":501,"operation":"idempotent_workspace","workspace":"MGL5-INF-0501"}},"fixture_provenance":"SOURCE_DERIVED_TYPED_MINIMAL: repeated workspace-directory creation; seed derived from CASE_ID."},
    {"case_id":"MGL5-INF-0504","capability_id":"d11_orchestration_probe","arguments":{"case_id":"MGL5-INF-0504","variant":"normal","fixture":{"seed":504,"nodes":["A","B","C"],"dependencies":[["A","B"],["B","C"]],"artifact_validation_required":True}},"fixture_provenance":"SOURCE_LITERAL: dependency chain A→B→C and B artifact validation."},
    {"case_id":"MGL5-INF-0506","capability_id":"d11_orchestration_probe","arguments":{"case_id":"MGL5-INF-0506","variant":"normal","fixture":{"seed":506,"nodes":["A","B","C","D"],"dependencies":[["A","B"],["A","C"],["B","D"],["C","D"]]}},"fixture_provenance":"SOURCE_LITERAL: nodes A, B, C, D; D depends on B and C."},
    {"case_id":"MGL5-INF-0507","capability_id":"d11_orchestration_probe","arguments":{"case_id":"MGL5-INF-0507","variant":"normal","fixture":{"seed":507,"nodes":["A","B","C"],"dependencies":[["A","B"],["B","C"],["C","A"]]}},"fixture_provenance":"SOURCE_LITERAL: cycle A→B→C→A."},
    {"case_id":"MGL5-INF-0508","capability_id":"d11_orchestration_probe","arguments":{"case_id":"MGL5-INF-0508","variant":"normal","fixture":{"seed":508,"failures_before_success":2,"max_attempts":3}},"fixture_provenance":"SOURCE_LITERAL: two failures followed by success on third attempt."},
    {"case_id":"MGL5-INF-0511","capability_id":"d11_orchestration_probe","arguments":{"case_id":"MGL5-INF-0511","variant":"normal","fixture":{"seed":511,"timeout_seconds":3.0,"task_duration_seconds":3.5}},"fixture_provenance":"SOURCE_LITERAL: task duration exceeds 3-second limit; 3.5 seconds is the deterministic over-limit test point."},
]
