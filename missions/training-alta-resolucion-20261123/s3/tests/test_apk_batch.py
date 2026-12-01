from __future__ import annotations

from metagente_luna_s3.apk_inventory_exec import apk_inventory
from metagente_luna_s3.apk_inventory_oracle import apk_inventory_oracle
from metagente_luna_s3.apk_signature_exec import apk_signature_verify
from metagente_luna_s3.apk_signature_oracle import apk_signature_oracle
from metagente_luna_s3.format_exec import dex_inspect
from metagente_luna_s3.format_oracle import dex_header_oracle, dex_tables_oracle
from metagente_luna_s3.registry import REGISTRY
from metagente_luna_s4.apk_batch import APK_ENTRIES
from metagente_luna_s4.apk_batch import CASES as APK_CASES
from metagente_luna_s4.batch2 import CASES as BATCH2


def test_apk_inventory_plan_is_registered_but_fixture_hmac_is_not_android_signing():
    expected = {
        "MGL5-INF-0065": "apk_inventory",
        "MGL5-INF-0066": "apk_signature_verify",
    }
    assert {row["case_id"]: row["capability_id"] for row in APK_CASES} == expected
    assert "apk_inventory" in REGISTRY
    # INF-0066 currently implements a test-only HMAC envelope, not APK v1/v2/v3/v4.
    # Leave it unregistered and blocked instead of crediting it as signature verification.
    assert "apk_signature_verify" not in REGISTRY


def test_apk_inventory_normal_plan_passes_independent_central_directory_oracle():
    inventory = apk_inventory(APK_ENTRIES)
    assert apk_inventory_oracle({"entries": APK_ENTRIES}, inventory)["ok"] is True
    assert APK_CASES[0]["case_id"] == "MGL5-INF-0065"


def test_hmac_signature_helper_is_fixture_only_and_not_credited_as_apk_signing():
    signature = apk_signature_verify(APK_ENTRIES, "valid")
    assert signature["status"] == "VALID"
    assert signature["archive_unchanged"] is True
    assert signature["algorithm"] == "HMAC-SHA256-TEST-FIXTURE"
    assert apk_signature_oracle(
        {"entries": APK_ENTRIES, "signature_mode": "valid"}, signature
    )["ok"] is True


def test_dex_header_and_cross_table_plans_pass_independent_oracles():
    by_id = {row["case_id"]: row for row in BATCH2}
    header_args = by_id["MGL5-INF-0067"]["arguments"]
    header = dex_inspect(header_args["payload_hex"], "header")
    assert dex_header_oracle(header_args, header)["ok"] is True
    table_args = by_id["MGL5-INF-0068"]["arguments"]
    tables = dex_inspect(table_args["payload_hex"], "tables")
    assert dex_tables_oracle(table_args, tables)["ok"] is True
