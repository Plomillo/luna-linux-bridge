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
