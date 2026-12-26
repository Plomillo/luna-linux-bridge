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

CASES.extend([
    _case(361, {"actor_role": "user", "required_role": "administrator"}),
    _case(362, {"requester": "user-A", "resource_owner": "user-B"}),
    _case(363, {"permissions": ["read"], "operation": "read"}),
    _case(364, {"marker": "SYNTHETIC_SECRET_", "files": {"config.txt": "safe=true\\napi_key=SYNTHETIC_SECRET_DEMO"}}),
    _case(365, {"token": "SYNTHETIC_TOKEN_VALUE", "log": "request=/api token=SYNTHETIC_TOKEN_VALUE status=200"}),
])

CASES.extend([
    _case(366, {"hostname": "localhost", "payload_hex": "73796e7468657469632d6170706c69636174696f6e"}),
    _case(367, {"key": "synthetic-at-rest-key", "plaintext_hex": "73796e7468657469632d64617461", "salt_hex": "00112233445566778899aabbccddeeff"}),
    _case(368, {"password": "synthetic-password", "salt_hex": "00112233445566778899aabbccddeeff", "n": 16384, "r": 8, "p": 1}),
    _case(369, {"left": "synthetic-secret", "right": "synthetic-secret"}),
    _case(370, {"hostname": "localhost"}),
])

CASES.extend([
    _case(371, {"certificate": {"serial": "0371-LEAF", "issuer": "CN=MGL5-LAB-CA"},
                "revocation_policy": "ENFORCE", "revoked_serials": ["0371-LEAF"]}),
    _case(372, {"payload_hex": "7369676e65642d61727469666163742d30333732"}),
    _case(373, {"payload_hex": "4d474c352d494e462d30333733", "mutation_offset": 0, "mutation_mask": 1}),
    _case(374, {"components": [
        {"name": "lib-alpha", "version": "1.2.3", "direct": True},
        {"name": "lib-beta", "version": "2.0.0", "direct": False},
    ]}),
])

CASES.extend([
    _case(375, {"dependencies": [{"name": "log4j-core", "version": "2.14.1"}],
                "advisories": [{"package": "log4j-core", "vulnerable_versions": ["2.14.1"],
                                "cve": "CVE-2021-44228", "database": "NVD-CVE-2021-44228-static-fixture-snapshot"}]}),
    _case(376, {"requirements": ["lib-alpha>=1.0", "lib-beta==2.1.0"]}),
    _case(377, {"manifest": {"lib-alpha": "1.2.3", "lib-beta": "2.0.0"},
                "lockfile": {"lib-alpha": "1.2.3", "lib-beta": "1.9.0"}}),
    _case(378, {"candidate": "reqeusts", "known_packages": ["requests", "urllib3", "numpy"],
                "similarity_threshold": 0.8}),
])
