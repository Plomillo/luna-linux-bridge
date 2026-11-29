"""Independent readback regression tests for generated F01 newc initramfs artifacts."""
import hashlib
import json
import stat
import struct
import sys
import tempfile
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.independent_validation import IndependentValidationError, _canonical, _contained_regular_file, _validate_newc, validate_functional_evidence
from runtime.orchestrator import run_product_pipeline
from runtime.uf_factory import manufacture_family_template


def _newc_record(name, payload, mode, inode):
    encoded_name = name.encode("utf-8") + b"\x00"
    fields = [
        inode, mode, 0, 0, 1, 0, len(payload),
        0, 0, 0, 0, len(encoded_name), 0,
    ]
    record = bytearray(b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields))
    record.extend(encoded_name)
    record.extend(b"\x00" * ((-len(record)) % 4))
    record.extend(payload)
    record.extend(b"\x00" * ((-len(record)) % 4))
    return bytes(record)


def _newc(entries):
    archive = bytearray()
    for inode, (name, payload, mode) in enumerate(entries, start=1):
        archive.extend(_newc_record(name, payload, mode, inode))
    archive.extend(_newc_record("TRAILER!!!", b"", 0, len(entries) + 1))
    return bytes(archive)


class IndependentPathConfinementTests(unittest.TestCase):
    def test_rejects_symlinked_parent_that_escapes_workspace(self):
        with tempfile.TemporaryDirectory() as temporary, tempfile.TemporaryDirectory() as outside:
            root = Path(temporary)
            external = Path(outside)
            (external / "receipt.json").write_text("{}", encoding="utf-8")
            (root / "evidence").symlink_to(external, target_is_directory=True)
            with self.assertRaisesRegex(IndependentValidationError, "symbolic-link component"):
                _contained_regular_file(root, Path("evidence/receipt.json"), "functional evidence")

    def test_rejects_symlinked_leaf_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "evidence").mkdir()
            target = root / "target.json"
            target.write_text("{}", encoding="utf-8")
            (root / "evidence" / "receipt.json").symlink_to(target)
            with self.assertRaisesRegex(IndependentValidationError, "symbolic-link component"):
                _contained_regular_file(root, Path("evidence/receipt.json"), "functional evidence")

    def test_rejects_non_regular_leaf(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "artifacts").mkdir()
            with self.assertRaisesRegex(IndependentValidationError, "not a regular file"):
                _contained_regular_file(root, Path("artifacts"), "functional output")

    def test_rejects_parent_that_is_not_a_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "artifacts").write_text("not-a-directory", encoding="utf-8")
            with self.assertRaisesRegex(IndependentValidationError, "parent is not a directory"):
                _contained_regular_file(root, Path("artifacts/output.bin"), "functional output")


class IndependentReceiptBindingTests(unittest.TestCase):
    def _workspace(self, operation="BUILD_A", include_authorization=True):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "evidence").mkdir()
        (root / "project.manifest.json").write_text(
            json.dumps({"project_id": "UF-PROJ-0991"}), encoding="utf-8"
        )
        receipt = {
            "mission_id": "UF-PROJ-0991",
            "operation": operation,
            "result": "PASS",
            "outputs": {},
        }
        if include_authorization:
            receipt["authorization_id"] = "AUTH-0991"
        receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
        evidence = root / "evidence" / "functional-receipt.json"
        evidence.write_text(json.dumps(receipt), encoding="utf-8")
        return root, evidence, receipt

    def test_rejects_receipt_for_different_operation(self):
        root, evidence, receipt = self._workspace(operation="BUILD_A")
        authorization = {
            "mission_id": "UF-PROJ-0991",
            "operation": "BUILD_A",
            "authorization_id": "AUTH-0991",
        }
        with self.assertRaisesRegex(IndependentValidationError, "does not bind this mission and operation"):
            validate_functional_evidence(
                root, "UF-PROJ-0991", "BUILD_B", authorization, evidence, receipt
            )

    def test_rejects_duplicate_output_paths_in_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "evidence").mkdir()
            (root / "artifacts").mkdir()
            (root / "project.manifest.json").write_text(
                json.dumps({"project_id": "UF-PROJ-0991"}), encoding="utf-8"
            )
            output = root / "artifacts" / "result.bin"
            output.write_bytes(b"verified")
            declaration = {
                "path": "artifacts/result.bin",
                "sha256": hashlib.sha256(b"verified").hexdigest(),
                "size_bytes": len(b"verified"),
            }
            receipt = {
                "mission_id": "UF-PROJ-0991",
                "operation": "BUILD_A",
                "authorization_id": "AUTH-0991",
                "result": "PASS",
                "outputs": {"first": declaration, "second": dict(declaration)},
            }
            receipt["receipt_sha256"] = hashlib.sha256(_canonical(receipt)).hexdigest()
            evidence = root / "evidence" / "functional-receipt.json"
            evidence.write_text(json.dumps(receipt), encoding="utf-8")
            authorization = {
                "mission_id": "UF-PROJ-0991",
                "operation": "BUILD_A",
                "authorization_id": "AUTH-0991",
            }
            with self.assertRaisesRegex(IndependentValidationError, "more than once"):
                validate_functional_evidence(
                    root, "UF-PROJ-0991", "BUILD_A", authorization, evidence, receipt
                )

    def test_rejects_receipt_without_exact_authorization_id(self):
        root, evidence, receipt = self._workspace(include_authorization=False)
        authorization = {
            "mission_id": "UF-PROJ-0991",
            "operation": "BUILD_A",
            "authorization_id": "AUTH-0991",
        }
        with self.assertRaisesRegex(IndependentValidationError, "authorization does not exactly match"):
            validate_functional_evidence(
                root, "UF-PROJ-0991", "BUILD_A", authorization, evidence, receipt
            )


def _elf64_with_interpreter(interpreter="/lib64/ld-linux-x86-64.so.2"):
    encoded_path = interpreter.encode("utf-8") + b"\x00"
    ident = b"\x7fELF" + bytes([2, 1, 1]) + b"\x00" * 9
    header = struct.pack("<HHIQQQIHHHHHH", 2, 62, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    program_header = struct.pack("<IIQQQQQQ", 3, 0, 120, 0, 0, len(encoded_path), len(encoded_path), 1)
    return ident + header + program_header + encoded_path


def _elf64_dynamic(needed=(), machine=62):
    strings = b"\x00" + b"\x00".join(item.encode("ascii") for item in needed) + (b"\x00" if needed else b"")
    offsets = []
    cursor = 1
    for item in needed:
        offsets.append(cursor)
        cursor += len(item) + 1
    dynamic_offset = 176
    string_offset = dynamic_offset + 16 * (len(needed) + 3)
    dynamic_entries = [(1, value) for value in offsets]
    dynamic_entries.extend([(5, string_offset), (10, len(strings)), (0, 0)])
    dynamic = b"".join(struct.pack("<qQ", tag, value) for tag, value in dynamic_entries)
    total_size = string_offset + len(strings)
    ident = b"\x7fELF" + bytes([2, 1, 1]) + b"\x00" * 9
    header = struct.pack("<HHIQQQIHHHHHH", 2, machine, 1, 0, 64, 0, 0, 64, 56, 2, 0, 0, 0)
    load = struct.pack("<IIQQQQQQ", 1, 0, 0, 0, 0, total_size, total_size, 4096)
    dyn = struct.pack("<IIQQQQQQ", 2, 0, dynamic_offset, dynamic_offset, 0, len(dynamic), len(dynamic), 8)
    return ident + header + load + dyn + dynamic + strings


class IndependentNewcValidationTests(unittest.TestCase):
    def _validate(self, entries):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        archive = Path(temporary.name) / "initramfs.cpio"
        archive.write_bytes(_newc(entries))
        return _validate_newc(archive)

    def test_second_pass_resolves_direct_elf_dt_needed_dependency(self):
        report = self._validate([
            ("init", _elf64_dynamic(["libfoo.so"]), stat.S_IFREG | 0o755),
            ("lib", b"", stat.S_IFDIR | 0o755),
            ("lib/libfoo.so", _elf64_dynamic(), stat.S_IFREG | 0o755),
        ])
        closure = report["elf"]["dependency_closure"]
        self.assertTrue(closure["complete"])
        self.assertEqual(closure["object_count"], 2)
        self.assertEqual(closure["dependencies"][0]["resolved_path"], "lib/libfoo.so")

    def test_second_pass_resolves_transitive_elf_dt_needed_dependencies(self):
        report = self._validate([
            ("init", _elf64_dynamic(["libfoo.so"]), stat.S_IFREG | 0o755),
            ("lib", b"", stat.S_IFDIR | 0o755),
            ("lib/libfoo.so", _elf64_dynamic(["libbar.so"]), stat.S_IFREG | 0o755),
            ("lib/libbar.so", _elf64_dynamic(), stat.S_IFREG | 0o755),
        ])
        closure = report["elf"]["dependency_closure"]
        self.assertEqual(closure["object_count"], 3)
        self.assertEqual(closure["dependency_count"], 2)
        self.assertEqual(set(closure["objects"]), {"init", "lib/libfoo.so", "lib/libbar.so"})

    def test_second_pass_rejects_dependency_with_incompatible_elf_machine(self):
        with self.assertRaisesRegex(IndependentValidationError, "ELF dependency ABI mismatch"):
            self._validate([
                ("init", _elf64_dynamic(["libfoo.so"]), stat.S_IFREG | 0o755),
                ("lib", b"", stat.S_IFDIR | 0o755),
                ("lib/libfoo.so", _elf64_dynamic(machine=183), stat.S_IFREG | 0o755),
            ])

    def test_second_pass_rejects_unresolved_transitive_elf_dependency(self):
        with self.assertRaisesRegex(IndependentValidationError, "lib/libfoo.so needs libbar.so"):
            self._validate([
                ("init", _elf64_dynamic(["libfoo.so"]), stat.S_IFREG | 0o755),
                ("lib", b"", stat.S_IFDIR | 0o755),
                ("lib/libfoo.so", _elf64_dynamic(["libbar.so"]), stat.S_IFREG | 0o755),
            ])

    def test_second_pass_validates_elf64_dynamic_loader_inside_archive(self):
        report = self._validate([
            ("init", _elf64_with_interpreter(), stat.S_IFREG | 0o755),
            ("lib64", b"", stat.S_IFDIR | 0o755),
            ("lib64/ld-linux-x86-64.so.2", _elf64_dynamic(), stat.S_IFREG | 0o755),
        ])
        self.assertEqual(report["init_format"], "ELF")
        self.assertEqual(report["elf"]["elf_class"], 64)
        self.assertEqual(report["elf"]["elf_machine"], 62)
        self.assertTrue(report["elf"]["interpreter_required"])
        self.assertTrue(report["interpreter_verified"])
        self.assertEqual(report["interpreter_path"], "/lib64/ld-linux-x86-64.so.2")

    def test_second_pass_rejects_elf64_with_missing_dynamic_loader(self):
        with self.assertRaisesRegex(IndependentValidationError, "ELF interpreter is absent"):
            self._validate([
                ("init", _elf64_with_interpreter(), stat.S_IFREG | 0o755),
            ])

    def test_second_pass_rejects_truncated_elf_program_header_table(self):
        malformed = _elf64_with_interpreter()[:100]
        with self.assertRaisesRegex(IndependentValidationError, "program-header table is invalid or truncated"):
            self._validate([
                ("init", malformed, stat.S_IFREG | 0o755),
            ])

    def test_second_pass_reads_archive_and_confirms_executable_shebang_interpreter(self):
        report = self._validate([
            ("init", b"#!/bin/sh\necho ready\n", stat.S_IFREG | 0o755),
            ("bin", b"", stat.S_IFDIR | 0o755),
            ("bin/sh", b"#!/bin/busybox\n", stat.S_IFREG | 0o755),
        ])
        self.assertTrue(report["init_present"])
        self.assertTrue(report["init_executable"])
        self.assertEqual(report["interpreter_path"], "/bin/sh")
        self.assertTrue(report["interpreter_verified"])

    def test_second_pass_rejects_missing_interpreter_in_archive(self):
        with self.assertRaisesRegex(IndependentValidationError, "interpreter is absent"):
            self._validate([
                ("init", b"#!/bin/sh\necho ready\n", stat.S_IFREG | 0o755),
            ])

    def test_second_pass_rejects_non_executable_interpreter_in_archive(self):
        with self.assertRaisesRegex(IndependentValidationError, "interpreter is not executable"):
            self._validate([
                ("init", b"#!/bin/sh\necho ready\n", stat.S_IFREG | 0o755),
                ("bin/sh", b"shell", stat.S_IFREG | 0o644),
            ])

    def test_second_pass_rejects_directory_as_interpreter(self):
        with self.assertRaisesRegex(IndependentValidationError, "interpreter is absent or not a regular file"):
            self._validate([
                ("init", b"#!/bin/sh\necho ready\n", stat.S_IFREG | 0o755),
                ("bin", b"", stat.S_IFDIR | 0o755),
                ("bin/sh", b"", stat.S_IFDIR | 0o755),
            ])

    def test_second_pass_rejects_executable_init_with_unknown_format(self):
        with self.assertRaisesRegex(IndependentValidationError, "neither an ELF executable nor a shebang script"):
            self._validate([
                ("init", b"not-an-executable-format", stat.S_IFREG | 0o755),
            ])


class F01IndependentReadbackIntegrationTests(unittest.TestCase):
    def test_orchestrator_report_contains_interpreter_check_from_persisted_cpio(self):
        mission_id = "UF-PROJ-0091"
        request = {
            "mission_id": mission_id,
            "title": "F01 independent initramfs readback",
            "objective": "Build a bounded newc initramfs and independently inspect its persisted archive",
            "operation": "manufacture",
            "product_families": ["F01"],
            "knowledge_domains": ["D01"],
            "acceptance_criteria": ["Archive contains executable init", "Shebang interpreter is present and executable"],
            "constraints": ["No modification outside project workspace"],
        }
        authorization = {
            "approved": True,
            "mission_id": mission_id,
            "operation": "BUILD_INITRAMFS",
            "engine_ids": ["M05", "M16"],
            "authorization_id": "F01-INDEPENDENT-READBACK-TEST",
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = manufacture_family_template(request, root / "workspaces")
            rootfs = root / "rootfs"
            (rootfs / "bin").mkdir(parents=True)
            init = rootfs / "init"
            init.write_bytes(b"#!/bin/sh\necho ready\n")
            init.chmod(0o755)
            interpreter = rootfs / "bin" / "sh"
            interpreter.write_bytes(b"#!/bin/busybox\necho shell\n")
            interpreter.chmod(0o755)

            receipt = run_product_pipeline(
                workspace, "BUILD_INITRAMFS", authorization, rootfs
            )

            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["independent_validation"]["result"], "PASS")
            report_path = workspace / "evidence" / "independent-validation-report.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            cpio = next(
                item for item in report["checked_outputs"]
                if item["path"] == "artifacts/os/initramfs.cpio"
            )
            self.assertTrue(cpio["format_check"]["interpreter_verified"])
            self.assertEqual(cpio["format_check"]["interpreter_path"], "/bin/sh")
            self.assertEqual(cpio["format_check"]["format"], "newc (070701)")


if __name__ == "__main__":
    unittest.main()
