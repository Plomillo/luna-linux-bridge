"""Source-grounded Git commit-signature verification case MGL5-INF-0467."""
CASES = [
    {
        "case_id": "MGL5-INF-0467",
        "capability_id": "d10_git_sign_probe",
        "arguments": {
            "case_id": "MGL5-INF-0467",
            "variant": "normal",
            "fixture": {
                "seed": 467,
                "signer_email": "c05-fixture@example.invalid",
                "message": "MGL5-INF-0467 signed commit fixture",
            },
        },
        "fixture_provenance": "SOURCE_BOUND_TEST_ONLY_ED25519_SIGNING_KEYS_GENERATED_AT_PLAN_COMPILATION",
    }
]
