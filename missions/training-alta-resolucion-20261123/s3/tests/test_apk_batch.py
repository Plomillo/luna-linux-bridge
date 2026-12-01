from __future__ import annotations

from metagente_luna_s3.apk_inventory_exec import apk_inventory
from metagente_luna_s3.apk_inventory_oracle import apk_inventory_oracle
from metagente_luna_s3.apk_signature_exec import apk_signature_verify
from metagente_luna_s3.apk_signature_oracle import apk_signature_oracle
from metagente_luna_s3.format_exec import dex_inspect
from metagente_luna_s3.format_oracle import dex_header_oracle
from metagente_luna_s3.registry import REGISTRY
from metagente_luna_s4.apk_batch import APK_ENTRIES, CASES


def test_apk_inventory_signature_helpers_are_not_promoted_and_dex_remains_materialized():
    expected = {
        "MGL5-INF-0065": "apk_inventory",
        "MGL5-INF-0066": "apk_signature_verify",
        "MGL5-INF-0067": "dex_header",
    }
    assert {row["case_id"]: row["capability_id"] for row in CASES} == expected
    assert "dex_header" in REGISTRY
    assert "apk_inventory" not in REGISTRY
    assert "apk_signature_verify" not in REGISTRY


def test_apk_inventory_and_signature_normal_plans_pass_independent_oracles():
    inventory = apk_inventory(APK_ENTRIES)
    assert apk_inventory_oracle({"entries": APK_ENTRIES}, inventory)["ok"] is True

    signature = apk_signature_verify(APK_ENTRIES, "valid")
    assert signature["status"] == "VALID"
    assert signature["archive_unchanged"] is True
    assert apk_signature_oracle(
        {"entries": APK_ENTRIES, "signature_mode": "valid"}, signature
    )["ok"] is True


def test_dex_header_normal_plan_passes_independent_oracle():
    arguments = CASES[2]["arguments"]
    observed = dex_inspect(arguments["payload_hex"], "header")
    assert dex_header_oracle(arguments, observed)["ok"] is True
