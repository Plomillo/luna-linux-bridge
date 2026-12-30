import hashlib
import json
import pathlib
import sys
import pytest

S3=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(S3/"installer"))
from source_revision import verify_source_revision

def make_fixture(tmp_path):
    payload=tmp_path/"payload.json"
    installed=tmp_path/"installed.json"
    manifest=tmp_path/"manifest.json"
    raw=json.dumps({"branch":"work/c05-v4-d15-control-repair-20261202",
                    "source_commit":"a"*40,
                    "included_paths":["runtime"],"excluded_paths":["reports"],
                    "private_key_material_found":False},sort_keys=True,indent=2).encode()+bytes([10])
    payload.write_bytes(raw)
    installed.write_bytes(raw)
    manifest.write_text(json.dumps({"source_branch":"work/c05-v4-d15-control-repair-20261202",
        "source_commit":"a"*40,"files":[{"path":"payload_assets/source/SOURCE_REVISION.json",
        "sha256":hashlib.sha256(raw).hexdigest(),"size":len(raw)}]}))
    return payload,installed,manifest

def test_source_revision_is_byte_exact_and_manifest_bound(tmp_path):
    payload,installed,manifest=make_fixture(tmp_path)
    result=verify_source_revision(payload,installed,manifest)
    assert result["status"]=="PASS"
    assert result["source_commit"]=="a"*40

def test_source_revision_rejects_installed_content_mismatch(tmp_path):
    payload,installed,manifest=make_fixture(tmp_path)
    installed.write_bytes(installed.read_bytes()+b" ")
    with pytest.raises(ValueError,match="BYTES_MISMATCH"):
        verify_source_revision(payload,installed,manifest)

def test_source_revision_rejects_manifest_commit_mismatch(tmp_path):
    payload,installed,manifest=make_fixture(tmp_path)
    doc=json.loads(manifest.read_text())
    doc["source_commit"]="b"*40
    manifest.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match="COMMIT_MANIFEST_MISMATCH"):
        verify_source_revision(payload,installed,manifest)

def test_source_revision_rejects_manifest_hash_mismatch(tmp_path):
    payload,installed,manifest=make_fixture(tmp_path)
    doc=json.loads(manifest.read_text())
    doc["files"][0]["sha256"]="0"*64
    manifest.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match="PAYLOAD_MANIFEST_HASH_MISMATCH"):
        verify_source_revision(payload,installed,manifest)
