from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "local-ai-runtime" / "deploy"


class Qwen3OmniDeploymentContractTests(unittest.TestCase):
    def test_launcher_has_one_explicit_qwen3_omni_model_service(self):
        launcher = (DEPLOY / "bin" / "luna-model-2g").read_text()
        self.assertIn("start qwen3-omni", launcher)
        self.assertIn("luna-model-qwen3-omni.service", launcher)
        units = set(re.findall(r"\"(luna-model-[^\"]+\.service)\"", launcher))
        self.assertEqual(units, {"luna-model-qwen4.service", "luna-model-qwen3-omni.service"})

    def test_core_uses_only_the_qwen3_omni_model_state_not_a_generic_omni_agent_state(self):
        core = (ROOT / "local-ai-runtime" / "qwen3_omni_qwen4_core.py").read_text()
        self.assertIn("QWEN3_OMNI_ACTIVE", core)
        legacy_state = "OMNI" + "_ACTIVE"
        self.assertNotIn(legacy_state, core.replace("QWEN3_OMNI_ACTIVE", ""))

    def test_qwen3_omni_service_uses_the_existing_exact_gguf_and_projector(self):
        unit = (DEPLOY / "systemd" / "user" / "luna-model-qwen3-omni.service").read_text()
        self.assertIn("Qwen3-Omni-30B-A3B-Instruct-Q4_K_M.gguf", unit)
        self.assertIn("mmproj-Qwen3-Omni-30B-A3B-Instruct-Q8_0.gguf", unit)
        self.assertIn("Slice=luna-models.slice", unit)
        self.assertIn("MemoryMax=2G", unit)

    def test_two_gib_is_hard_ceiling_not_a_reserved_memory_target(self):
        slice_unit = (DEPLOY / "systemd" / "user" / "luna-models.slice").read_text()
        qwen4 = (DEPLOY / "systemd" / "user" / "luna-model-qwen4.service.d" /
                 "90-qwen-memory-ceiling.conf").read_text()
        omni = (DEPLOY / "systemd" / "user" / "luna-model-qwen3-omni.service").read_text()
        for content in (slice_unit, qwen4, omni):
            self.assertIn("MemoryMax=2G", content)
            self.assertIn("MemorySwapMax=0", content)
        def memory_high_bytes(content):
            match = re.search(r"(?m)^MemoryHigh=(\\d+)([KMG])$", content)
            self.assertIsNotNone(match, "a soft working-set threshold must be explicit")
            amount, unit = int(match.group(1)), match.group(2)
            return amount * {"K": 1024, "M": 1024**2, "G": 1024**3}[unit]

        hard_max = 2 * 1024**3
        self.assertEqual(memory_high_bytes(slice_unit), hard_max)
        for content in (qwen4, omni):
            self.assertGreater(memory_high_bytes(content), 0)
            self.assertLessEqual(memory_high_bytes(content), hard_max)
        self.assertIn("working-set budget", qwen4)
        self.assertIn("soft pressure threshold", qwen4)
        self.assertIn("hard ceiling remains 2 GiB", qwen4)


if __name__ == "__main__":
    unittest.main()
