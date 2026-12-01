import importlib

APK = [
    {"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"},
    {"name": "resources.arsc", "data_hex": "01020304"},
    {"name": "classes.dex", "data_hex": "6465780a30333500"},
]


def test_synthetic_zip_inventory_helper_lists_required_member_names_without_mutation():
    apk_inventory = importlib.import_module("metagente_luna_s3.apk_inventory_exec").apk_inventory
    oracle = importlib.import_module("metagente_luna_s3.apk_inventory_oracle").apk_inventory_oracle
    observed = apk_inventory(APK)
    assert observed["members"] == ["AndroidManifest.xml", "classes.dex", "resources.arsc"]
    assert observed["present"] == {"manifest": True, "resources": True, "dex": True}
    assert observed["missing"] == []
    assert observed["zip_integrity"] is True
    assert observed["archive_unchanged"] is True
    assert oracle({"entries": APK}, observed)["ok"] is True


def test_apk_inventory_negative_missing_dex_and_boundary_empty_members():
    apk_inventory = importlib.import_module("metagente_luna_s3.apk_inventory_exec").apk_inventory
    oracle = importlib.import_module("metagente_luna_s3.apk_inventory_oracle").apk_inventory_oracle
    negative = apk_inventory([APK[0], APK[1]])
    assert negative["missing"] == ["classes.dex"]
    assert oracle({"entries": [APK[0], APK[1]]}, negative)["ok"] is True

    boundary_entries = [
        {"name": "AndroidManifest.xml", "data_hex": ""},
        {"name": "resources.arsc", "data_hex": ""},
        {"name": "classes.dex", "data_hex": ""},
    ]
    boundary = apk_inventory(boundary_entries)
    assert boundary["present"] == {"manifest": True, "resources": True, "dex": True}
    assert boundary["uncompressed_bytes"] == 0
    assert oracle({"entries": boundary_entries}, boundary)["ok"] is True

