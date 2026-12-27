from __future__ import annotations

from metagente_luna_s3.apk_exec import inventory
from metagente_luna_s3.apk_oracle import inventory_oracle
from metagente_luna_s4.batch7 import CASES


def test_apk_inventory_required_components_and_independent_oracle():
    plan = CASES[0]
    observed = inventory(**plan["arguments"])
    assert observed["zip_valid"] is True
    assert observed["missing_required"] == []
    assert observed["required_present"] == ["AndroidManifest.xml", "resources.arsc", "classes.dex"]
    assert inventory_oracle(plan["arguments"], observed)["ok"] is True

def test_apk_inventory_negative_missing_dex_is_reported_not_hidden():
    entries = [{"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"}, {"name": "resources.arsc", "data_hex": "00"}]
    observed = inventory(entries)
    assert observed["zip_valid"] is True
    assert observed["missing_required"] == ["classes.dex"]
    assert inventory_oracle({"entries": entries}, observed)["ok"] is True

def test_apk_inventory_boundary_minimal_three_entries():
    entries = [{"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"}, {"name": "resources.arsc", "data_hex": ""}, {"name": "classes.dex", "data_hex": "00"}]
    observed = inventory(entries)
    assert observed["entry_count"] == 3
    assert observed["missing_required"] == []
    assert inventory_oracle({"entries": entries}, observed)["ok"] is True


def test_apk_signature_v1_and_independent_oracle():
    import shutil

    import pytest

    from metagente_luna_s3.apk_exec import verify_signature
    from metagente_luna_s3.apk_oracle import signature_oracle
    from metagente_luna_s4.batch7 import CASES as BATCH7_CASES

    if not shutil.which("keytool") or not shutil.which("jarsigner"):
        pytest.skip("JDK signing tools are installed in the restricted C05 worker image")
    spec = next(row for row in BATCH7_CASES if row["case_id"] == "MGL5-INF-0066")
    observed = verify_signature(**spec["arguments"])
    assert observed["signature_valid"] is True
    assert observed["original_signature_valid"] is True
    assert observed["altered_bytes_rejected"] is True
    assert observed["private_key_exposed"] is False
    assert observed["trust_status"] == "SELF_SIGNED_TEST_CERTIFICATE_NOT_TRUSTED"
    assert signature_oracle(spec["arguments"], observed)["ok"] is True


def test_apk_signature_negative_and_boundary_controls():
    import shutil

    import pytest

    from metagente_luna_s4 import controls
    from metagente_luna_s4.independent_validator import _independent_control_accepts
    from metagente_luna_s4.runner import execute

    if not shutil.which("keytool") or not shutil.which("jarsigner"):
        pytest.skip("JDK signing tools are installed in the restricted C05 worker image")
    controls._build()
    for kind in ("negative", "boundary"):
        item = controls.CONTROLS["MGL5-INF-0066"][kind]
        result = execute(
            item["capability_id"], item["arguments"], "MGL5-INF-0066",
            run_kind=kind.upper(),
            control_metadata={
                "definition": f"APK JAR-v1 {kind} control",
                "expected_behavior": item["expect"],
                "source": f"controls.py:MGL5-INF-0066:{kind}",
            },
        )
        assert controls.accepts(item["expect"], result["observed"], result["lifecycle_status"]), result
        assert _independent_control_accepts(item["expect"], result["observed"], result["lifecycle_status"]), result
