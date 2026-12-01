"""Source-bound C05 batch eight: ZIP central/local-header comparison (INF-0069)."""
from __future__ import annotations

CASES = [{
    "case_id": "MGL5-INF-0069",
    "capability_id": "zip_central_directory",
    "arguments": {"entries": [{"name": "one.txt", "data_hex": "6f6e65"}, {"name": "two.txt", "data_hex": "74776f"}]},
    "fixture_provenance": "SOURCE-GROUNDED synthetic ZIP with two members; inspect local header names against central-directory names without extracting",
}]
