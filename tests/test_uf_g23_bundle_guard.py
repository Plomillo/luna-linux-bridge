from __future__ import annotations

import re
import stat
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "uf-independent-certification.yml"


def unpack_script() -> str:
    source = WORKFLOW.read_text(encoding="utf-8")
    start = source.index("- name: Safely unpack the evidence bundle as data")
    end = source.index("- name: Bind candidate to the completed producer run", start)
    section = source[start:end]
    match = re.search(r"<<'PY'\n(?P<script>.*?)\n\s+PY(?:\n|$)", section, re.DOTALL)
    assert match is not None, "G23 bundle-unpack Python heredoc must exist"
    script = textwrap.dedent(match.group("script"))
    compile(script, "g23_bundle_unpack.py", "exec")
    return script


def valid_members():
    names = [
        "uf-release-evidence-manifest.json",
        "bundle-index.json",
        *[f"evidence-reports/report-{index:02}.json" for index in range(24)],
    ]
    regular_file = (stat.S_IFREG | 0o644) << 16
    return [(name, b"{}", regular_file) for name in names]


def write_archive(path: Path, members) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload, external_attr in members:
            info = zipfile.ZipInfo(name)
            info.external_attr = external_attr
            archive.writestr(info, payload)


def run_unpack(tmp_path: Path, members):
    archive = tmp_path / "bundle.zip"
    target = tmp_path / "evidence-target"
    write_archive(archive, members)
    result = subprocess.run(
        [sys.executable, "-c", unpack_script(), str(archive), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result, target


def test_valid_bundle_is_extracted_and_flattened(tmp_path: Path):
    result, target = run_unpack(tmp_path, valid_members())

    assert result.returncode == 0, result.stderr
    assert (target / "uf-release-evidence-manifest.json").is_file()
    assert (target / "bundle-index.json").is_file()
    reports = [path for path in target.glob("*.json")
               if path.name not in {"uf-release-evidence-manifest.json", "bundle-index.json"}]
    assert len(reports) == 24
    assert not (target / "evidence-reports").exists()


@pytest.mark.parametrize(
    "unsafe_name",
    [
        "../outside.json",
        "/absolute.json",
        "evidence-reports/../outside.json",
        r"evidence-reports\outside.json",
    ],
)
def test_rejects_unsafe_member_paths(tmp_path: Path, unsafe_name: str):
    members = valid_members()
    members[2] = (unsafe_name, b"{}", members[2][2])

    result, _ = run_unpack(tmp_path, members)

    assert result.returncode != 0
    assert "unsafe bundle member path" in result.stderr
    assert not (tmp_path / "outside.json").exists()


def test_rejects_symlink_members(tmp_path: Path):
    members = valid_members()
    members[2] = (
        members[2][0],
        b"target",
        (stat.S_IFLNK | 0o777) << 16,
    )

    result, _ = run_unpack(tmp_path, members)

    assert result.returncode != 0
    assert "bundle member is not a regular file" in result.stderr


def test_rejects_duplicate_members(tmp_path: Path):
    members = valid_members()
    members.append(members[2])

    result, _ = run_unpack(tmp_path, members)

    assert result.returncode != 0
    assert "exactly 26 unique members" in result.stderr


def test_rejects_incomplete_inventory(tmp_path: Path):
    members = valid_members()[:-1]

    result, _ = run_unpack(tmp_path, members)

    assert result.returncode != 0
    assert "exactly 26 unique members" in result.stderr


def test_rejects_unexpected_member_location(tmp_path: Path):
    members = valid_members()
    members[2] = ("unexpected/report.json", b"{}", members[2][2])

    result, _ = run_unpack(tmp_path, members)

    assert result.returncode != 0
    assert "unexpected bundle member" in result.stderr


def test_rejects_empty_member(tmp_path: Path):
    members = valid_members()
    members[2] = (members[2][0], b"", members[2][2])

    result, _ = run_unpack(tmp_path, members)

    assert result.returncode != 0
    assert "bundle member size outside policy" in result.stderr


def test_rejects_oversized_member(tmp_path: Path):
    members = valid_members()
    members[2] = (members[2][0], b"x" * 10_000_001, members[2][2])

    result, _ = run_unpack(tmp_path, members)

    assert result.returncode != 0
    assert "bundle member size outside policy" in result.stderr
