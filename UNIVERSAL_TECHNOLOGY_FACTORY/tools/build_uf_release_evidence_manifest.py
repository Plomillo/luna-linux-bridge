#!/usr/bin/env python3
"""Build a hash-bound UF release evidence manifest without promoting certification."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from pathlib import Path

REPORTS = [
    "uf-m01-semantic-acceptance.json",
    "uf-m03-live-capability-resolution.json",
    "uf-m06-artifact-lifecycle.json",
    "uf-m07-isolated-tool.json",
    "uf-m07-m14-chain-acceptance.json",
    "uf-m15-m14-chain-acceptance.json",
    "uf-m11-m14-chain-acceptance.json",
    "uf-m08-training-evaluation.json",
    "uf-m09-f06-integration.json",
    "uf-m01-m27-executed-acceptance.json",
    "uf-m09-m08-chain-acceptance.json",
    "uf-m01-m02-chain-acceptance.json",
    "uf-m22-m23-chain-acceptance.json",
    "uf-m13-m14-chain-acceptance.json",
    "uf-m19-m20-cross-engine-chain.json",
    "uf-m21-m14-chain-acceptance.json",
    "uf-m25-m27-m14-chain-acceptance.json",
    "uf-m12-m18-m14-chain-acceptance.json",
    "uf-m04-m06-m14-chain-acceptance.json",
    "uf-m03-m10-m16-chain-acceptance.json",
    "uf-f01-f14-product-acceptance.json",
    "uf-m05-kernel-rootfs-boot.json",
    "uf-m04-software-acceptance.json",
    "uf-live-f02-acceptance.json",
]
CHAIN_ENGINES = {
    "uf-m07-m14-chain-acceptance.json": ["M07", "M14"],
    "uf-m15-m14-chain-acceptance.json": ["M15", "M14"],
    "uf-m11-m14-chain-acceptance.json": ["M11", "M14"],
    "uf-m09-m08-chain-acceptance.json": ["M09", "M08"],
    "uf-m01-m02-chain-acceptance.json": ["M01", "M02"],
    "uf-m22-m23-chain-acceptance.json": ["M22", "M23"],
    "uf-m13-m14-chain-acceptance.json": ["M13", "M14"],
    "uf-m19-m20-cross-engine-chain.json": ["M19", "M20"],
    "uf-m21-m14-chain-acceptance.json": ["M21", "M14"],
    "uf-m25-m27-m14-chain-acceptance.json": ["M03", "M14", "M25", "M26", "M27"],
    "uf-m12-m18-m14-chain-acceptance.json": ["M03", "M12", "M14", "M18"],
    "uf-m04-m06-m14-chain-acceptance.json": ["M03", "M04", "M05", "M06", "M14"],
    "uf-m03-m10-m16-chain-acceptance.json": ["M03", "M10", "M16"],
    "uf-m09-f06-integration.json": ["M09", "M24", "M16"],
}
CHAIN_FILES = set(CHAIN_ENGINES)

def canonical_hash(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--repository", default="Plomillo/luna-linux-bridge")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        raise SystemExit("candidate commit must be a full 40-character SHA")
    entries, parsed = [], {}
    missing = []
    for name in REPORTS:
        path = args.root / name
        if not path.is_file():
            missing.append(name)
            continue
        raw = path.read_bytes()
        try:
            report = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SystemExit(f"invalid evidence report {name}: {exc}") from exc
        if not isinstance(report, dict):
            raise SystemExit(f"evidence report is not a JSON object: {name}")
        status = report.get("result", report.get("acceptance_status"))
        if status != "PASS":
            # M01 emits a measurement report without a synthetic result field;
            # its own validator exits zero only after these explicit predicates.
            if name == "uf-m01-semantic-acceptance.json":
                if (report.get("classification_status") != "SEMANTIC_CLASSIFIED"
                        or report.get("intent") != "CREATE"
                        or report.get("family") != "F01"
                        or isinstance(report.get("peak_rss_bytes"), bool)
                        or not isinstance(report.get("peak_rss_bytes"), int)
                        or report["peak_rss_bytes"] > report.get("memory_limit_bytes", 0)
                        or len(report.get("artifact_sha256", "")) != 64
                        or len(report.get("corpus_sha256", "")) != 64):
                    raise SystemExit("M01 semantic measurement report failed its validator-specific acceptance predicates")
                status = "PASS"
            else:
                raise SystemExit(f"evidence report is not passing: {name}")
        parsed[name] = report
        entries.append({"name": name, "sha256": hashlib.sha256(raw).hexdigest(),
                        "size_bytes": len(raw), "result": report["result"],
                        "validator": report.get("validator")})
    if missing:
        raise SystemExit("required evidence reports missing: " + ", ".join(missing))

    products = parsed["uf-f01-f14-product-acceptance.json"]
    if products.get("product_family_count") != 14 or len(products.get("products", [])) != 14:
        raise SystemExit("F01-F14 product acceptance matrix does not contain exactly 14 families")
    product_ids = [item.get("family") for item in products["products"]]
    if product_ids != [f"F{i:02d}" for i in range(1, 15)] or any(item.get("result") != "PASS" for item in products["products"]):
        raise SystemExit("F01-F14 product acceptance is incomplete or not passing")

    engine_inventory = parsed["uf-m01-m27-executed-acceptance.json"]
    if engine_inventory.get("registered_engine_count") != 27 or engine_inventory.get("engines_with_executed_tests") != 27:
        raise SystemExit("M01-M27 engine execution inventory is incomplete")
    if engine_inventory.get("failed", 0) or engine_inventory.get("errors", 0) or engine_inventory.get("skipped", 0):
        raise SystemExit("M01-M27 engine inventory contains failed, errored or skipped tests")

    integration = {f"M{i:02d}": [] for i in range(1, 28)}
    deterministic_replay = {f"M{i:02d}": [] for i in range(1, 28)}
    for name, engine_ids in CHAIN_ENGINES.items():
        report = parsed[name]
        for engine_id in engine_ids:
            integration[engine_id].append(name)
        cases = report.get("cases", [])
        for engine_id in engine_ids:
            if any("DETERMINISTIC" in str(case.get("case", "")).upper()
                   or "REPLAY" in str(case.get("case", "")).upper() for case in cases if isinstance(case, dict)):
                deterministic_replay[engine_id].append(name)

    # M03 live capability resolution is not counted as execution; only the explicit M03-M10-M16 chain is.
    # M17 is deliberately treated as the G23 trust gate, not a normal downstream adapter.
    engine_gaps = []
    for engine_id in integration:
        if engine_id == "M17":
            engine_gaps.append({"engine": engine_id, "missing": ["G23_EXTERNAL_SIGNED_READBACK"],
                                "reason": "M17 verifies an externally signed independent report; no external report/trust store is supplied in this workflow."})
        elif not integration[engine_id]:
            engine_gaps.append({"engine": engine_id, "missing": ["CROSS_ENGINE_INTEGRATION"],
                                "reason": "No passing typed cross-engine chain report is included in this release manifest."})

    report = {
        "schema_version": "1.0",
        "manifest_type": "UF_RELEASE_EVIDENCE_MANIFEST",
        "repository": args.repository,
        "candidate_commit": args.commit,
        "result": "PASS" if not missing else "FAIL",
        "evidence_report_count": len(entries),
        "evidence_reports": entries,
        "product_acceptance": {
            "status": "PASS", "product_family_count": 14,
            "tests_run": products.get("tests_run"),
            "families": product_ids,
            "evidence_report": "uf-f01-f14-product-acceptance.json",
        },
        "engine_execution": {
            "status": "PASS", "registered_engine_count": 27,
            "tests_run": engine_inventory.get("tests_run"),
            "passed": engine_inventory.get("passed"),
            "evidence_report": "uf-m01-m27-executed-acceptance.json",
        },
        "cross_engine_integration": {
            "covered_engines": [engine for engine, chains in integration.items() if chains],
            "engine_chain_map": {engine: sorted(set(chains)) for engine, chains in integration.items()},
            "missing_or_special_gates": engine_gaps,
        },
        "deterministic_replay_coverage": {
            "engines_with_replay_chain": [engine for engine, chains in deterministic_replay.items() if chains],
            "chain_map": {engine: sorted(set(chains)) for engine, chains in deterministic_replay.items() if chains},
        },
        "security_and_isolation": {
            "f02_digest_pinned_isolated_acceptance": "PASS",
            "m05_kernel_initramfs_boot_acceptance": "PASS",
            "m04_software_manufacturing_acceptance": "PASS",
        },
        "certification_chain": {
            "G23_independent_validation": "NOT_PERFORMED",
            "G23_external_signed_report": "MISSING",
            "G23_trust_store": "NOT_CONFIGURED_IN_UF_WORKFLOW",
            "G24_certification": "NOT_PERFORMED",
            "M17": "BLOCKED_UNTIL_EXTERNAL_ATTESTATION_AND_OUT_OF_BAND_TRUST_STORE",
            "certification_status": "NOT_CERTIFIED",
            "automatic_certification_propagation": False,
        },
        "blockers": [
            "A genuinely independent G23 validator must inspect this exact candidate commit and the complete evidence manifest, then issue a signed report.",
            "The G23 public key must be configured out-of-band in the M17 trust store; the producer workflow cannot self-authorize that key.",
            "A distinct G24 certifier must review the G23 report and evidence, then issue a separate signed certification decision.",
            "M17 is intentionally not treated as G23; it only verifies an external report and leaves certification_status NOT_CERTIFIED.",
        ],
        "limitations": [
            "A passing repository test or engine chain does not prove complete production deployment acceptance.",
            "The engine integration map is based on explicit passing chain reports; it does not infer missing chains from unit tests.",
            "M04-M06, M12/M18 and M25-M27 chains are bounded engine-operation acceptance, not complete product capabilities.",
            "The F01-F14 matrix executes repository positive, negative and pipeline-integration tests; external deployment acceptance remains separate.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    report["manifest_sha256"] = canonical_hash(report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "evidence_report_count": len(entries),
                      "product_families": 14, "engines": 27,
                      "engines_with_cross_engine_integration": len(report["cross_engine_integration"]["covered_engines"]),
                      "g23": "NOT_PERFORMED", "g24": "NOT_PERFORMED",
                      "certification_status": "NOT_CERTIFIED", "manifest_sha256": report["manifest_sha256"]}, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
