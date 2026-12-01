from __future__ import annotations

from metagente_luna_s3.zip_central_exec import inspect_archive
from metagente_luna_s3.zip_central_oracle import independent_oracle
from metagente_luna_s4.batch8 import CASES


def test_zip_central_directory_normal_matches_local_headers():
    plan = CASES[0]
    observed = inspect_archive(**plan["arguments"])
    assert observed["archive_opened"] is True
    assert observed["mismatches"] == []
    assert observed["crc_ok"] is True
    assert independent_oracle(plan["arguments"], observed)["ok"] is True


def test_zip_central_directory_negative_mismatch_detected_without_extract():
    entries = [{"name": "central.bin", "local_name_override": "local__.bin", "data_hex": "78"}]
    observed = inspect_archive(entries)
    assert observed["discrepancy_detected"] is True
    assert observed["mismatches"] == [{"central_name": "central.bin", "local_name": "local__.bin"}]
    assert observed["extraction_performed"] is False
    assert independent_oracle({"entries": entries}, observed)["ok"] is True


def test_zip_central_directory_boundary_single_empty_member():
    entries = [{"name": "empty.txt", "data_hex": ""}]
    observed = inspect_archive(entries)
    assert observed["entry_count"] == 1
    assert observed["mismatches"] == []
    assert observed["extraction_performed"] is False
    assert independent_oracle({"entries": entries}, observed)["ok"] is True
