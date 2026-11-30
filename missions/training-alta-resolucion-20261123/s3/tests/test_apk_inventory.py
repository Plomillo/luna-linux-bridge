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
