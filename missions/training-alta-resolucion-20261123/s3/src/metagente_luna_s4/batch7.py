"""Source-bound C05 batch seven: APK container inventory (INF-0065)."""
from __future__ import annotations

from metagente_luna_s4.batch2 import _DEX_HEX

CASES = [{
    "case_id": "MGL5-INF-0065",
    "capability_id": "apk_inventory",
    "arguments": {"entries": [
        {"name": "AndroidManifest.xml", "data_hex": "3c6d616e69666573742f3e"},
        {"name": "resources.arsc", "data_hex": "00"},
        {"name": "classes.dex", "data_hex": _DEX_HEX},
    ]},
    "fixture_provenance": "SOURCE-GROUNDED MINIMAL SYNTHETIC APK ZIP: manifest/resources entries plus existing deterministic DEX fixture; inventory-only scope, no signature or Android semantic claim",
}]


CASES.append({
    "case_id": "MGL5-INF-0066",
    "capability_id": "apk_signature",
    "arguments": {
        "case_id": "MGL5-INF-0066",
        "variant": "normal",
        "entries": [
            {"name": "AndroidManifest.xml", "data_hex": "3c6d616e6966657374207061636b6167653d226f72672e6c6f756b736e612e74657374222f3e"},
            {"name": "classes.dex", "data_hex": _DEX_HEX},
        ],
    },
    "fixture_provenance": "SOURCE_DERIVED_SYNTHETIC_APK: JAR-v1 signed APK fixture; ephemeral self-signed test certificate is never a trust anchor",
})
