import importlib

APK_ENTRIES = [
    {"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"},
    {"name": "resources.arsc", "data_hex": "01020304"},
    {"name": "classes.dex", "data_hex": "6465780a30333500"},
]


def test_fixture_hmac_envelope_helper_distinguishes_valid_invalid_and_absent_not_android_signing():
    executor = importlib.import_module("metagente_luna_s3.apk_signature_exec").apk_signature_verify
    oracle = importlib.import_module("metagente_luna_s3.apk_signature_oracle").apk_signature_oracle

    for mode, expected in (("valid", "VALID"), ("invalid", "INVALID"), ("absent", "ABSENT")):
        arguments = {"entries": APK_ENTRIES, "signature_mode": mode}
        observed = executor(APK_ENTRIES, mode)
        assert observed["status"] == expected
        assert observed["archive_unchanged"] is True
        if mode != "absent":
            assert observed["algorithm"] == "HMAC-SHA256-TEST-FIXTURE"
        assert oracle(arguments, observed)["ok"] is True


