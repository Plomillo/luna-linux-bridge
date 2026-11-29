#!/usr/bin/env python3
"""Live M03 execution chains from M25-M27 media engines into M14 acceptance."""
from __future__ import annotations
import argparse, base64, hashlib, io, json, struct, sys, wave
from pathlib import Path
UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
from runtime.engine_execution import EngineExecutionError, execute_engine
MISSION = "UF-PROJ-9275"
AUTH = {"approved": True, "mission_id": MISSION, "engine_ids": ["M03", "M14", "M25", "M26", "M27"], "authorization_id": "UF-M25-M27-M14-CI-ACCEPTANCE-9275"}
CAPABILITIES = {"acceptance-evidence": "1", "acceptance-evidence-digest": "1", "acceptance-status": "1"}

def media_payloads():
    ppm = b"P6\\n2 1\\n255\\n" + bytes([255, 0, 0, 0, 255, 0])
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as audio:
        audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(8000)
        audio.writeframes(struct.pack("<hhhh", 0, 1000, -1000, 0))
    webm = bytes.fromhex("1a45dfa387428284") + b"webm" + bytes.fromhex("18538067ff")
    return {"M25": {"image_base64": base64.b64encode(ppm).decode("ascii"), "transform": "flip_horizontal"},
            "M26": {"wav_base64": base64.b64encode(wav_buffer.getvalue()).decode("ascii")},
            "M27": {"video_base64": base64.b64encode(webm).decode("ascii")}}

def boundary_payload(engine_id):
    if engine_id == "M25":
        raw = b"P6\\n20000 10000\\n255\\n"
        return {"image_base64": base64.b64encode(raw).decode("ascii"), "transform": "inspect"}
    if engine_id == "M26":
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(8000); audio.writeframes(b"")
        return {"wav_base64": base64.b64encode(buffer.getvalue()).decode("ascii")}
    webm = bytes.fromhex("1a45dfa387428284") + b"webm" + bytes.fromhex("18538067ff")
    return {"video_base64": base64.b64encode(webm).decode("ascii")}

def negative_payload(engine_id):
    if engine_id == "M25":
        return {"image_base64": base64.b64encode(b"not-an-image").decode("ascii"), "transform": "inspect"}
    if engine_id == "M26":
        return {"wav_base64": base64.b64encode(b"not-a-wave").decode("ascii")}
    bad = bytes.fromhex("1a45dfa387428284") + b"mkv " + bytes.fromhex("18538067ff")
    return {"video_base64": base64.b64encode(bad).decode("ascii")}

def run_graph(engine_id, payload, authorization=AUTH, evidence_path="/result/evidence_content"):
    graph = [
        {"id": "media", "engine_id": engine_id, "provides": CAPABILITIES, "payload": payload},
        {"id": "accept", "depends_on": ["media"], "engine_id": "M14", "requires": CAPABILITIES,
         "payload": {"acceptance_criteria": [f"{engine_id}_MEDIA_RESULT_VALID"],
                     "test_results": [{"criterion": f"{engine_id}_MEDIA_RESULT_VALID", "status": None,
                                       "evidence_content": None, "evidence_sha256": None}]},
         "input_bindings": [
             {"from_component": "media", "source_path": evidence_path, "target_path": "/test_results/0/evidence_content"},
             {"from_component": "media", "source_path": "/result/evidence_sha256", "target_path": "/test_results/0/evidence_sha256"},
             {"from_component": "media", "source_path": "/result/acceptance_status", "target_path": "/test_results/0/status"}]}]
    return execute_engine("M03", MISSION, {"operation": "EXECUTE_COMPONENT_GRAPH", "components": graph}, authorization)["result"]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    payloads, cases = media_payloads(), []
    for engine_id in ("M25", "M26", "M27"):
        first = run_graph(engine_id, payloads[engine_id])
        assert first["result"] == "PASS" and first["execution_performed"] is True
        assert [item["engine_id"] for item in first["execution_order"]] == [engine_id, "M14"]
        source = first["component_receipts"]["media"]["result"]
        accepted = first["component_receipts"]["accept"]["result"]
        assert source["acceptance_status"] == "PASS" and len(source["evidence_sha256"]) == 64
        assert accepted["result"] == "PASS" and accepted["passed"] == 1
        cases.append({"case": f"{engine_id}_TO_M14_POSITIVE_INTEGRATION", "status": "PASS", "evidence_sha256": source["evidence_sha256"]})
        replay = run_graph(engine_id, payloads[engine_id])
        replay_source = replay["component_receipts"]["media"]["result"]
        assert replay_source["evidence_content"] == source["evidence_content"]
        assert replay_source["evidence_sha256"] == source["evidence_sha256"]
        cases.append({"case": f"{engine_id}_DETERMINISTIC_EVIDENCE_REPLAY", "status": "PASS"})
        negative = run_graph(engine_id, negative_payload(engine_id))
        if engine_id == "M25":
            assert negative["result"] == "FAIL" and negative["component_receipts"]["accept"]["result"]["result"] == "FAIL"
        else:
            assert negative["result"] == "FAIL" and negative["failed_component"] == "media"
            assert negative["downstream_execution_aborted"] is True and "accept" not in negative["component_receipts"]
        cases.append({"case": f"{engine_id}_INVALID_MEDIA_NEGATIVE_AND_FAIL_CLOSED", "status": "PASS"})
        boundary = run_graph(engine_id, boundary_payload(engine_id))
        assert boundary["result"] == "PASS"
        cases.append({"case": f"{engine_id}_MINIMUM_OR_MAXIMUM_VALID_BOUNDARY", "status": "PASS"})
        wrong = run_graph(engine_id, payloads[engine_id], evidence_path="/result/sha256")
        assert wrong["resolution_status"] == "BLOCKED" and wrong["execution_performed"] is False
        cases.append({"case": f"{engine_id}_WRONG_EVIDENCE_POINTER_PREFLIGHT_BLOCK", "status": "PASS"})
        denied = {**AUTH, "engine_ids": ["M03", engine_id], "authorization_id": f"UF-{engine_id}-M14-DENIED-9275"}
        try:
            run_graph(engine_id, payloads[engine_id], authorization=denied)
            raise AssertionError("M03 executed unauthorized M14")
        except EngineExecutionError:
            cases.append({"case": f"{engine_id}_UNAUTHORIZED_M14_DENIED", "status": "PASS"})
    report = {"schema_version": "1.0", "validator": "UF-M25-M27-M14-CROSS-ENGINE-ACCEPTANCE-V1",
              "result": "PASS" if all(item["status"] == "PASS" for item in cases) else "FAIL",
              "mission_id": MISSION, "engines": ["M03", "M14", "M25", "M26", "M27"],
              "cases": cases, "case_count": len(cases),
              "coverage_dimensions": ["positive", "negative", "boundary", "integration", "regression"],
              "execution_environment": {"python": sys.version.split()[0], "mode": "bounded-in-process-no-subprocess"},
              "limitations": ["M25 validates bounded image structures and PPM pixel transforms; it does not decode PNG/JPEG pixel data.",
                              "M26 validates and analyzes integer PCM WAV; it does not decode compressed audio codecs.",
                              "M27 validates selected MP4/WebM container structure; it does not decode or render video frames.",
                              "M14 verifies the declared criterion and evidence digest; it is not G23 independent validation.",
                              "This chain is bounded engine integration evidence, not product certification."],
              "certification_status": "NOT_CERTIFIED", "independent_validation": "NOT_PERFORMED"}
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "case_count": len(cases), "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
