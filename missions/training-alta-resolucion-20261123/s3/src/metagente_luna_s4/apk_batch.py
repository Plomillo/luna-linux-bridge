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
    },
    {
        "case_id": "MGL5-INF-0066",
        "capability_id": "apk_signature_verify",
        "arguments": {"entries": APK_ENTRIES, "signature_mode": "valid"},
    },
    {
        "case_id": "MGL5-INF-0067",
        "capability_id": "dex_header",
        "arguments": {"payload_hex": _DEX_FIXTURE.hex()},
    },
]
