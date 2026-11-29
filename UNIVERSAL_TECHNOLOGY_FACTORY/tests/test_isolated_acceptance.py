import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.isolated_acceptance import IsolationError, _build_command, _resolve_image, run_acceptance_suite
from runtime.uf_factory import main as uf_main


class IsolatedAcceptancePolicyTests(unittest.TestCase):
    def test_requires_out_of_band_digest_pinned_image(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(IsolationError, "digest-pinned"):
                _resolve_image()

    def test_rejects_mutable_image_tag(self):
        with patch.dict(os.environ, {"UF_ACCEPTANCE_SANDBOX_IMAGE": "python:3.12"}):
            with self.assertRaisesRegex(IsolationError, "digest-pinned"):
                _resolve_image()

    def test_builds_default_deny_container_command(self):
        image = "registry.example/uf/python@sha256:" + "a" * 64
        command = _build_command("docker", Path("/tmp/uf-workspace"), image)
        joined = " ".join(command)
        for control in (
            "--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true", "--pids-limit=64",
            "--memory=512m", "--memory-swap=512m", "--cpus=1",
            "--user=65534:65534", "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m",
            "readonly", "-I", "-B",
        ):
            self.assertIn(control, joined)
        self.assertNotIn("--privileged", command)
        self.assertFalse(any(item == "-e" or item.startswith("--env") for item in command))
        self.assertIn("-c", command)
        self.assertIn("/workspace/src", command[-1])
        self.assertIn("UF_TESTS_RUN=", command[-1])
        self.assertIn("unittest.defaultTestLoader.discover", command[-1])

    def test_refuses_to_fall_back_when_docker_is_unavailable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tests").mkdir()
            with patch.dict(os.environ, {"UF_ACCEPTANCE_SANDBOX_IMAGE": "python@sha256:" + "a" * 64}):
                with patch("runtime.isolated_acceptance.shutil.which", return_value=None):
                    with self.assertRaisesRegex(IsolationError, "refusing non-isolated"):
                        run_acceptance_suite(root)

    def test_rejects_nested_symlinks_before_starting_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            outside = root / "outside.py"
            outside.write_text("print('outside')", encoding="utf-8")
            (root / "tests" / "test_escape.py").symlink_to(outside)
            with patch.dict(os.environ, {"UF_ACCEPTANCE_SANDBOX_IMAGE": "registry.example/uf/python@sha256:" + "a" * 64}):
                with self.assertRaisesRegex(IsolationError, "symbolic links"):
                    run_acceptance_suite(root)

    def test_rejects_oversized_acceptance_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            (root / "tests" / "test_large.py").write_bytes(b"x" * (50_000_001))
            with patch.dict(os.environ, {"UF_ACCEPTANCE_SANDBOX_IMAGE": "registry.example/uf/python@sha256:" + "a" * 64}):
                with self.assertRaisesRegex(IsolationError, "50 MB"):
                    run_acceptance_suite(root)

    def test_rejects_symlinked_workspace_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            target.mkdir()
            (target / "tests").mkdir()
            link = root / "workspace-link"
            link.symlink_to(target, target_is_directory=True)
            with patch.dict(os.environ, {"UF_ACCEPTANCE_SANDBOX_IMAGE": "python@sha256:" + "a" * 64}):
                with self.assertRaisesRegex(IsolationError, "must not be a symbolic link"):
                    run_acceptance_suite(link)

    def test_factory_cli_exposes_isolated_acceptance_and_returns_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            report = {"result": "PASS", "runner": "UF-DOCKER-ACCEPTANCE-V1"}
            output = io.StringIO()
            with patch("runtime.isolated_acceptance.run_acceptance_suite", return_value=report) as runner:
                with contextlib.redirect_stdout(output):
                    code = uf_main(["isolated-acceptance", temporary])
            self.assertEqual(code, 0)
            runner.assert_called_once()
            self.assertEqual(json.loads(output.getvalue()), report)

    def test_rejects_unbounded_timeout_and_output_limit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tests").mkdir()
            with self.assertRaisesRegex(IsolationError, "timeout_seconds"):
                run_acceptance_suite(root, timeout_seconds=0)
            with self.assertRaisesRegex(IsolationError, "output_limit_bytes"):
                run_acceptance_suite(root, output_limit_bytes=100)


if __name__ == "__main__":
    unittest.main()
