import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from louksna_local_ai_runtime import LocalRuntimeError, RuntimeConfig, _voice_contract, discover_local_assets, run_voice_task

class LocalVoiceBridgeTests(unittest.TestCase):
    def make_config(self, root):
        launcher=root/"luna-model-2g"; omni=root/"luna-omni-voice"; speak=root/"luna-speak"; env=root/"voice.env"
        for path in (launcher,omni,speak):
            path.write_text("#!/bin/sh\nexit 0\n"); path.chmod(0o755)
        model=root/"es_ES-sharvard-medium.onnx"; model.write_bytes(b"onnx")
        voice_config=root/"es_ES-sharvard-medium.onnx.json"
        voice_config.write_text(json.dumps({"language":{"code":"es_ES"},"speaker_id_map":{"M":0,"F":1},"audio":{"sample_rate":22050}}))
        env.write_text(f"PIPER_VOICE_MODEL={model}\nPIPER_VOICE_CONFIG={voice_config}\nPIPER_SPEAKER_ID=1\nPIPER_LOCALE=es_ES\n")
        return RuntimeConfig(launcher,omni,speak,env)

    def test_female_voice_contract_uses_sharvard_speaker_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg=self.make_config(Path(tmp))
            voice=_voice_contract(cfg)
            self.assertEqual(voice["speaker_id"],1)
            self.assertEqual(voice["speaker_label"],"F")
            self.assertEqual(voice["locale"],"es_ES")

    def test_rejects_non_female_speaker(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg=self.make_config(Path(tmp))
            cfg.voice_env.write_text(cfg.voice_env.read_text().replace("PIPER_SPEAKER_ID=1","PIPER_SPEAKER_ID=0"))
            with self.assertRaisesRegex(LocalRuntimeError,"PIPER_SPEAKER_ID_MUST_BE_FEMALE_1"):
                _voice_contract(cfg)

    def test_audio_bridge_includes_qwen4_handoff_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cfg=self.make_config(root)
            audio=root/"input.wav"; audio.write_bytes(b"RIFF"+b"\0"*128)
            workspace=root/"workspace"; workspace.mkdir()
            calls=[]
            def fake_run(command,**kwargs):
                calls.append(command)
                if command[1:] == ["status"]:
                    return type("Result",(),{"returncode":0,"stdout":"qwen4 ready","stderr":""})()
                return type("Result",(),{"returncode":0,"stdout":"transcripción y respuesta","stderr":""})()
            with patch("louksna_local_ai_runtime.load_config",return_value=cfg), patch("louksna_local_ai_runtime.subprocess.run",side_effect=fake_run):
                result=run_voice_task(audio,workspace,"Responde en español.")
            self.assertIn("--execute-task",calls[1])
            self.assertIn("--workspace",calls[1])
            self.assertEqual(result["status"],"LOCAL_VOICE_TASK_COMPLETED")
            self.assertEqual(result["voice"]["speaker_id"],1)

    def test_empty_omni_response_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cfg=self.make_config(root)
            audio=root/"input.wav"; audio.write_bytes(b"RIFF"+b"\0"*128)
            workspace=root/"workspace"; workspace.mkdir()
            def fake_run(command,**kwargs):
                if command[1:] == ["status"]:
                    return type("Result",(),{"returncode":0,"stdout":"ready","stderr":""})()
                return type("Result",(),{"returncode":0,"stdout":"","stderr":""})()
            with patch("louksna_local_ai_runtime.load_config",return_value=cfg), patch("louksna_local_ai_runtime.subprocess.run",side_effect=fake_run):
                with self.assertRaisesRegex(LocalRuntimeError,"EMPTY_TEXT"):
                    run_voice_task(audio,workspace,"test")

    def test_inventory_detects_installed_model_filenames_and_female_speaker_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); model=root/"Qwen4-35B-A3B-AD-IQ2-Quality.gguf"; model.write_bytes(b"gguf")
            omni=root/"Qwen3-Omni-30B-A3B-Instruct-Q4_K_M.gguf"; omni.write_bytes(b"gguf")
            proj=root/"mmproj-Qwen3-Omni-30B-A3B-Instruct-Q8_0.gguf"; proj.write_bytes(b"mmproj")
            voice=root/"es_ES-sharvard-medium.onnx"; voice.write_bytes(b"onnx")
            (root/"es_ES-sharvard-medium.onnx.json").write_text(json.dumps({"language":{"code":"es_ES"},"speaker_id_map":{"M":0,"F":1}}))
            result=discover_local_assets([root])
            self.assertEqual(len(result["installed_model_files"]),3)
            self.assertTrue(result["piper_voice_files"][0]["female_speaker_verified"])

if __name__=="__main__": unittest.main()
