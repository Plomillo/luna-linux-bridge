"""Source-bound normal plans for APK inventory, signature, and DEX header cases."""
from __future__ import annotations

from metagente_luna_s4.batch2 import _DEX_FIXTURE

APK_ENTRIES = [
    {"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"},
    {"name": "resources.arsc", "data_hex": "01020304"},
    {"name": "classes.dex", "data_hex": "6465780a30333500"},
]

CASES = [
    {
        "case_id": "MGL5-INF-0065",
        "capability_id": "apk_inventory",
        "arguments": {"entries": APK_ENTRIES},
        "fixture_provenance": "SOURCE_BOUND_APK_INVENTORY: deterministic ZIP fixture with required AndroidManifest.xml, resources.arsc and classes.dex; central-directory inventory independently parsed.",
    },
    {
        "case_id": "MGL5-INF-0066",
        "capability_id": "apk_signature_verify",
        "arguments": {"entries": APK_ENTRIES, "signature_mode": "valid"},
        "fixture_provenance": "TEST_ONLY_HMAC_ENVELOPE: not Android APK signing v1/v2/v3/v4; intentionally not registered or credited as a completed signature-verification plan.",
    },
]
