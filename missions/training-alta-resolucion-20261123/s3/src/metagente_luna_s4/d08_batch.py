"""Source-bound D08 cases INF-0351..0360; synthetic fixtures only."""
def _case(number, fixture):
    return {"case_id": f"MGL5-INF-{number:04d}", "capability_id": "d08_security_probe",
            "arguments": {"case_id": f"MGL5-INF-{number:04d}", "variant": "normal", "fixture": fixture},
            "fixture_provenance": f"SOURCE_DERIVED_D08_SYNTHETIC_FIXTURE: FX-MGL5-INF-{number:04d}; no production credentials or external targets"}

CASES = [
    _case(351, {"assets": ["api", "database"], "actors": ["user", "administrator"], "trust_boundaries": ["client-api", "api-database"]}),
    _case(352, {"ports": [49504], "scope": "127.0.0.1"}),
    _case(353, {"users": {"synthetic-user": {"password": "synthetic-correct"}}, "username": "synthetic-user", "password": "synthetic-correct"}),
    _case(354, {"users": {"synthetic-user": {"password": "synthetic-correct"}}, "username": "synthetic-user", "password": "synthetic-wrong"}),
    _case(355, {"users": {"synthetic-user": {"password": "synthetic-correct"}}, "username": "unknown-user", "password": "synthetic-wrong"}),
    _case(356, {"mfa_required": True, "mfa_verified": False, "privileged": True}),
    _case(357, {"token": {"signature_valid": True, "expires_at": 999}, "now": 1000}),
    _case(358, {"key": "synthetic-test-key", "payload": "synthetic-payload"}),
    _case(359, {"token": {"signature_valid": True, "audience": "service-A"}, "expected_audience": "service-B"}),
    _case(360, {"old_session": "session-before-auth", "new_session": "session-after-auth", "authenticated": True}),
]
