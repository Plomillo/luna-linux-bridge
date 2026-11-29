"""Independent HTTP response and state oracle for selected D06 cases."""
from __future__ import annotations

import gzip
import json


def http_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "source case and variant binding"}
    if observed.get("loopback_only") is not True or observed.get("external_network_used") is not False:
        return {"ok": False, "method": "loopback isolation assertion"}
    ok = False
    if case_id == "MGL5-INF-0272":
        if variant in {"normal", "boundary"}:
            ok = (
                observed.get("status") == 200
                and observed.get("headers", {}).get("content-type") == "application/json"
                and observed.get("parsed_json") == {"case_id": case_id, "status": "ok"}
                and observed.get("contract_ok") is True
            )
        else:
            ok = (
                observed.get("status") == 200
                and observed.get("headers", {}).get("content-type") == "text/plain"
                and observed.get("parsed_json") == {"case_id": "wrong"}
                and observed.get("contract_ok") is False
            )
    elif case_id == "MGL5-INF-0273":
        if variant == "negative":
            ok = observed.get("status") == 400 and observed.get("resource_count") == 0 and observed.get("resources") == []
        else:
            resources = observed.get("resources", [])
            payload = resources[0].get("payload") if len(resources) == 1 else None
            ok = (
                observed.get("status") == 201
                and observed.get("resource_count") == 1
                and len(resources) == 1
                and observed.get("parsed_json", {}).get("id") == resources[0].get("id")
                and observed.get("headers", {}).get("location", "").endswith(resources[0].get("id", ""))
                and (payload == {"name": ""} if variant == "boundary" else payload == {"name": case_id})
            )
    elif case_id == "MGL5-INF-0274":
        expected_value = {"value": ""} if variant == "boundary" else {"value": "same"}
        expected_version = 2 if variant == "negative" else 1
        ok = (
            observed.get("statuses") == [204, 204]
            and observed.get("write_requests") == 2
            and observed.get("final_value") == expected_value
            and observed.get("version") == expected_version
        )
    elif case_id == "MGL5-INF-0275":
        chain = observed.get("redirect_chain", [])
        if variant == "normal":
            ok = (
                observed.get("cycle_detected") is False
                and observed.get("redirect_hops") == 2
                and observed.get("final_status") == 200
                and [row["path"] for row in chain] == ["/start", "/middle", "/final"]
            )
        elif variant == "negative":
            ok = (
                observed.get("cycle_detected") is True
                and observed.get("final_status") is None
                and observed.get("redirect_hops") == 1
                and [row["path"] for row in chain] == ["/start", "/middle"]
            )
        else:
            ok = (
                observed.get("cycle_detected") is False
                and observed.get("redirect_hops") == 1
                and observed.get("final_status") == 200
                and [row["path"] for row in chain] == ["/start", "/final"]
            )
    elif case_id == "MGL5-INF-0276":
        if variant == "normal":
            ok = observed.get("status") == 400 and observed.get("length_mismatch") is True and observed.get("declared_length") > observed.get("actual_length")
        elif variant == "negative":
            ok = observed.get("status") == 200 and observed.get("length_mismatch") is True and observed.get("declared_length") < observed.get("actual_length")
        else:
            ok = observed.get("status") == 200 and observed.get("length_mismatch") is False and observed.get("declared_length") == observed.get("actual_length") == 0
    elif case_id == "MGL5-INF-0277":
        expected = {"normal": "Wikipedia in chunks.", "negative": "Wikipedia corrupted.", "boundary": "abc"}[variant]
        expected_sizes = {"normal": [4, 5, 11], "negative": [4, 5, 11], "boundary": [1, 1, 1]}[variant]
        ok = (
            observed.get("status") == 200
            and observed.get("decoded") == expected
            and observed.get("headers", {}).get("transfer-encoding") == "chunked"
            and observed.get("three_chunks_fixture") is True
            and observed.get("chunk_sizes") == expected_sizes
            and observed.get("framing_valid") is True
            and observed.get("trailers", {}).get("x-fixture-checksum") == "fixture-sha256"
        )
    elif case_id == "MGL5-INF-0278":
        try:
            decompressed = gzip.decompress(bytes.fromhex(observed.get("body_hex", "")))
            decoded = True
        except (OSError, EOFError, ValueError):
            decompressed = b""
            decoded = False
        expected = b"" if variant == "boundary" else json.dumps(
            {"case_id": case_id, "payload": "compressed"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        if variant == "negative":
            ok = decoded and observed.get("accept_encoding_sent") is True and decompressed != expected
        else:
            ok = decoded and observed.get("accept_encoding_sent") is True and decompressed == expected and observed.get("decompressed_hex") == expected.hex()
    elif case_id == "MGL5-INF-0279":
        first_body = bytes.fromhex(observed.get("first_body_hex", ""))
        second_body = bytes.fromhex(observed.get("second_body_hex", ""))
        expected_validator = {
            "normal": '"v1"',
            "negative": '"wrong"',
            "boundary": 'W/"v1"',
        }[variant]
        if variant == "negative":
            ok = (
                observed.get("first_status") == 200
                and observed.get("second_status") == 200
                and observed.get("validator_sent") == expected_validator
                and first_body == second_body == b'{"version":1}'
                and observed.get("cached_body_reused") is False
                and bytes.fromhex(observed.get("reused_body_hex", "")) == second_body
            )
        else:
            ok = (
                observed.get("first_status") == 200
                and observed.get("second_status") == 304
                and observed.get("validator_sent") == expected_validator
                and first_body == b'{"version":1}'
                and second_body == b""
                and observed.get("cached_body_reused") is True
                and bytes.fromhex(observed.get("reused_body_hex", "")) == first_body
            )
    elif case_id == "MGL5-INF-0280":
        body = bytes.fromhex(observed.get("body_hex", ""))
        expected = bytes.fromhex(observed.get("expected_body_hex", ""))
        expected_length = {"normal": 100, "negative": 101, "boundary": 1}[variant]
        start, end = (int(x) for x in observed.get("range_header", "bytes=0-0").removeprefix("bytes=").split("-"))
        ok = (
            observed.get("status") == 206
            and observed.get("body_length") == expected_length
            and len(body) == expected_length
            and body == expected
            and observed.get("headers", {}).get("content-range") == f"bytes {start}-{end}/512"
        )
    return {
        "ok": bool(ok),
        "method": "independent HTTP contract, resource-state, redirect, compression, cache, and range checks",
    }
