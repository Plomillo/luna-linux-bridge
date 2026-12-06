import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from louksna_local_ai_runtime import Engine, LocalModelRuntime, LocalRuntimeError, RuntimeConfig, _assistant_text, _engine, discover_local_assets

class LocalRuntimeContractTests(unittest.TestCase):
    def test_engine_rejects_non_loopback_bind(self):
        with patch.dict(os.environ, {"LOUKSNA_OMNI_BIN":"/bin/true","LOUKSNA_OMNI_MODEL":"/etc/hosts","LOUKSNA_OMNI_HOST":"0.0.0.0"}, clear=False):
            with self.assertRaisesRegex(LocalRuntimeError, "NON_LOCAL_BIND_FORBIDDEN"): _engine("OMNI", "Qwen3-Omni")
    def test_engine_requires_absolute_paths(self):
        with patch.dict(os.environ, {"LOUKSNA_OMNI_BIN":"python","LOUKSNA_OMNI_MODEL":"/etc/hosts"}, clear=False):
            with self.assertRaisesRegex(LocalRuntimeError, "PATH_MUST_BE_ABSOLUTE"): _engine("OMNI", "Qwen3-Omni")
    def test_engine_requires_explicit_backend_launch_arguments(self):
        with patch.dict(os.environ, {"LOUKSNA_OMNI_BIN":"/bin/true","LOUKSNA_OMNI_MODEL":"/etc/hosts","LOUKSNA_OMNI_ARGS_JSON":"[]"}, clear=False):
            with self.assertRaisesRegex(LocalRuntimeError, "SERVER_ARGS_REQUIRED"): _engine("OMNI", "Qwen3-Omni")
    def test_response_requires_content(self):
        with self.assertRaisesRegex(LocalRuntimeError, "MISSING_CONTENT"): _assistant_text({"choices":[]})
    def test_response_extracts_content(self):
        self.assertEqual(_assistant_text({"choices":[{"message":{"content":" recibido "}}]}), "recibido")
    def test_inventory_detects_onnx_voice_files_and_marks_gender_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); voice=root/"es_ES-test-medium.onnx"; voice.write_bytes(b"onnx")
            (root/"es_ES-test-medium.onnx.json").write_text(json.dumps({"language":{"code":"es_ES"}}))
            result=discover_local_assets([root])
            self.assertEqual(len(result["piper_spanish_voices"]),1)
            self.assertEqual(result["piper_spanish_voices"][0]["gender_status"],"UNVERIFIED")
    def test_inventory_detects_qwen_model_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for folder,model_type in (("Qwen3-Omni","qwen3_omni_moe"),("Qwen4-35B-A3B","qwen4")):
                target=root/folder; target.mkdir(); (target/"config.json").write_text(json.dumps({"model_type":model_type}))
                (target/"model.safetensors").write_bytes(b"weights")
            result=discover_local_assets([root])
            self.assertEqual(len(result["qwen3_omni_models"]),1)
            self.assertEqual(len(result["qwen4_35b_a3b_models"]),1)
    def test_inventory_is_read_only_and_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=discover_local_assets([Path(tmp)])
            self.assertEqual(result["status"],"INVENTORY_ONLY_NOT_EXECUTED")
            self.assertEqual(result["qwen3_omni_models"],[])
            self.assertEqual(result["qwen4_35b_a3b_models"],[])
    def test_close_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); a=Engine("Qwen3-Omni",Path("/bin/true"),Path("/etc/hosts"),"127.0.0.1",8001,())
            b=Engine("Qwen4-35B-A3B",Path("/bin/true"),Path("/etc/hosts"),"127.0.0.1",8002,())
            runtime=LocalModelRuntime(RuntimeConfig(a,b,Path("/bin/true"),Path("/etc/hosts"),root/"piper.json","female"))
            runtime.close(); runtime.close()

if __name__=="__main__": unittest.main()
