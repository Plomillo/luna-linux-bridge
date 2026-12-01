from __future__ import annotations

import importlib
import hashlib
import io
import zipfile

APK_ENTRIES = [
    {"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"},
    {"name": "resources.arsc", "data_hex": "01020304"},
    {"name": "classes.dex", "data_hex": "6465780a30333500"},
]


def test_apk_signature_probe_distinguishes_valid_invalid_and_absent_fixture_signatures():
    executor = importlib.import_module("metagente_luna_s3.apk_signature_exec").apk_signature_verify
    oracle = importlib.import_module("metagente_luna_s3.apk_signature_oracle").apk_signature_oracle

    for mode, expected in (("valid", "VALID"), ("invalid", "INVALID"), ("absent", "ABSENT")):
        arguments = {"entries": APK_ENTRIES, "signature_mode": mode}
        runs = [executor(APK_ENTRIES, mode) for _ in range(3)]
        assert all(row["status"] == expected for row in runs)
        assert all(row["archive_unchanged"] is True for row in runs)
        assert all(row["input_entries_unchanged"] is True for row in runs)
        assert all(row["verification_scope"] == "TEST_FIXTURE_ONLY" for row in runs)
        assert runs[0]["archive_sha256"] == runs[1]["archive_sha256"] == runs[2]["archive_sha256"]
        assert all(oracle(arguments, row)["ok"] is True for row in runs)


def test_apk_signature_oracle_rejects_forged_status_and_tampered_archive_bytes():
    executor = importlib.import_module("metagente_luna_s3.apk_signature_exec").apk_signature_verify
    oracle = importlib.import_module("metagente_luna_s3.apk_signature_oracle").apk_signature_oracle
    valid_args = {"entries": APK_ENTRIES, "signature_mode": "valid"}
    observed = executor(APK_ENTRIES, "valid")

    forged_status = {**observed, "signature_valid": False, "status": "INVALID"}
    assert oracle(valid_args, forged_status)["ok"] is False

    raw = bytes.fromhex(observed["archive_hex"])
    with zipfile.ZipFile(io.BytesIO(raw)) as source:
        members = [(item.filename, source.read(item)) for item in source.infolist()]
    tampered = io.BytesIO()
    with zipfile.ZipFile(tampered, "w", compression=zipfile.ZIP_STORED) as target:
        for name, data in members:
            if name == "resources.arsc":
                data = b"tampered"
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            target.writestr(info, data)
    tampered_bytes = tampered.getvalue()
    tampered_observation = {
        **observed,
        "archive_hex": tampered_bytes.hex(),
        "archive_sha256": hashlib.sha256(tampered_bytes).hexdigest(),
        "archive_unchanged": True,
        "signature_valid": True,
        "status": "VALID",
    }
    assert oracle(valid_args, tampered_observation)["ok"] is False


def test_apk_signature_negative_and_boundary_controls_use_archive_recomputation():
    controls = importlib.import_module("metagente_luna_s4.controls")
    independent = importlib.import_module("metagente_luna_s4.independent_validator")
    executor = importlib.import_module("metagente_luna_s3.apk_signature_exec").apk_signature_verify

    rows = next(row for row in controls.run_controls() if row["case_id"] == "MGL5-INF-0066")
    assert set(rows["controls"]) == {"negative", "boundary"}
    for kind, mode, expected in (("negative", "invalid", "INVALID"), ("boundary", "absent", "ABSENT")):
        result = rows["controls"][kind]
        observed = result["observed"]
        expect = controls.CONTROLS["MGL5-INF-0066"][kind]["expect"]
        assert result["accepted"] is True
        assert controls.accepts(expect, observed, result["execution_status"]) is True
        assert independent._independent_control_accepts(expect, observed, result["execution_status"]) is True
        assert observed["status"] == expected
        assert observed["verification_scope"] == "TEST_FIXTURE_ONLY"

    valid_observation = executor(APK_ENTRIES, "valid")
    forged_invalid = {**valid_observation, "signature_valid": False, "status": "INVALID"}
    assert controls.accepts("apk-signature-invalid-detected", forged_invalid, "EXECUTED") is False
    assert independent._independent_control_accepts("apk-signature-invalid-detected", forged_invalid, "EXECUTED") is False
