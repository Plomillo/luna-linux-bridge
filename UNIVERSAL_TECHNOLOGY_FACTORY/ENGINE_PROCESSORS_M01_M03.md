# UF Functional Processor Slice — M01–M27

## Scope

The runtime exposes a bounded deterministic processor for each canonical engine M01–M27. M01 performs local multilingual E5 embedding inference against a bilingual labeled corpus with a strict TRAIN/VALIDATION split and content-addressed model/tokenizer hashes to classify intent and product family. The remaining processors retain their documented planning/specification or bounded execution scopes; none of these capabilities alone constitutes a complete domain engine.

| Engine | Implemented deterministic behavior | Execution boundary |
|---|---|---|
| M01 — Semantic interpretation | TF-IDF weighting, truncated-SVD latent semantic embeddings and supervised softmax heads trained on bilingual TRAIN records, bilingual TRAIN/VALIDATION corpus prototypes, held-out accuracy/coverage gates, clause-aware cosine ranking for intent and family, per-clause evidence, confidence/margin thresholds, explicit negation and ambiguity controls | Fails closed if the local corpus/model fails its held-out quality gate or request coverage is insufficient; no lexical classification fallback; no execution authorization |
| M02 — Architecture and planning | Objective decomposition, baseline architecture layers, constraint-to-acceptance-gate conversion | No architecture synthesis, resource sizing or gate verification |
| M03 — Dependency management | Component DAG validation plus a versioned registry covering all 27 runtime adapters; registered engine checks; capability/version resolution through dependency ancestry; bounded JSON-Pointer binding checks; live M10→M16 bytecode handoff | No OS package manager, external version solver, downloads or installation; graph-only preflight is explicitly not runtime resolution |
| M04 — Software manufacturing | Typed build-stage and unit/integration/acceptance test specification | Does not write or compile a product |
| M05 — Operating systems | Platform-target build stages and image validation checklist | Does not build, boot or mount an OS |
| M06 — AI manufacturing | Model lifecycle and required artifact specification | Does not train, quantize or serve a model |
| M07 — Agents | Agent lifecycle outline and deny-by-default tool policy | Does not instantiate agents or invoke tools |
| M08 — Training/evaluation | Training stages and evaluation criteria with holdout requirement | Does not train or evaluate a model |
| M09 — Data/knowledge | Data-model draft and quality-rule set | Does not ingest or transform datasets |
| M10 — Compilation/execution | Toolchain stages and deny-by-default execution constraints | Executes no command or compiler |
| M11 — Integration | Component inventory, declared integration graph and interface-check list | Does not resolve interfaces or integrate binaries |
| M12 — Diagnosis/repair | Reproduction workflow and evidence-first diagnostic plan | No root-cause claim and no repair execution |
| M13 — Optimization | Baseline/target-bound optimization plan and regression guards | Does not benchmark or modify products |
| M14 — Testing/validation | Acceptance-criterion verification matrix and test-level plan | Does not execute tests or validate claims |
| M15 — Security/supply chain | Asset/trust-boundary threat register and supply-chain control list | Does not perform scans or attestations |
| M16 — Packaging/distribution | Artifact/platform packaging plan and distribution checks | Does not package, sign or publish |
| M17 — Evidence/certification | Claim-to-evidence matrix and explicit certification gates | Does not validate evidence or certify |
| M18 — Observability/maintenance | Signal plan, service objective binding and maintenance controls | Does not deploy telemetry or operate services |
| M19 — Quantization | Quantization workflow and declared quality gates | Does not quantize tensors or measure quality |
| M20 — Compression | Compression workflow and integrity checks | Does not compress or benchmark artifacts |
| M21 — Pruning | Inventory-bound pruning plan and behavioral guards | Does not remove components |
| M22 — Language engineering | Language design outline and grammar/conformance requirements | Does not define a complete formal language |
| M23 — Compiler engineering | Compiler-stage architecture and conformance plan | Does not build a compiler |
| M24 — Interoperability | Source/target ecosystem cross-product matrix and boundary contracts | Does not create adapters or prove interoperability |
| M25 — Image engineering | Image pipeline outline and visual acceptance criteria | Does not generate or edit images |
| M26 — Audio engineering | Audio pipeline outline and audio acceptance criteria | Does not synthesize or process audio |
| M27 — Video engineering | Video pipeline outline and render acceptance criteria | Does not render video |

## API

From the repository root:

```python
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_processors import process_engine

semantic = process_engine("M01", {"request": "Build a utility soon."})
plan = process_engine("M02", {
    "objective": "Design API. Add tests.",
    "constraints": ["No network access", "Must be reproducible"],
})
dependencies = process_engine("M03", {
    "components": [
        {"id": "application", "depends_on": ["library"]},
        {"id": "library", "provides": {"runtime": "python-3.12"}},
    ],
})
software = process_engine("M04", {"software_requirements": {"language": "Python"}})
```

Every processor has a dedicated input contract in `ENGINE_RUNTIME.md` and returns exactly its declared output fields. Invalid, empty or structurally unsupported inputs are rejected. M03 component records require unique non-empty IDs; optional `depends_on` is an array of component IDs. Optional `provides` and `requires` are capability-to-value objects; a requirement is satisfied only by an exact value match from a declared provider. The processor reports unsatisfied requirements instead of silently resolving them.

## Safety and lifecycle

- `process_engine` exposes bounded deterministic processors for M01–M27.
- All processors produce plans, checklists, inventories or specifications; none authorizes execution.
- Malformed dependency graphs fail closed.
- M02 gates remain `NOT_VERIFIED`; M17 evidence rows remain `EVIDENCE_REQUIRED`.
- M01 performs bounded local clause-aware LSA semantic inference only; no external model download or network access is required at classification time. No product command, package installation, build, deployment, model training, media rendering or external tool is executed by this processor layer.
- All 27 remain `NOT_CERTIFIED`; functional product validation and independent validation are not provided by this layer.

## Tests

`tests/test_engine_processors.py` checks all 27 output contracts, semantic classification of English/Spanish requests, negation and ambiguity, planning gates, dependency ordering, unknown/duplicate/cyclic dependencies, capability matching and rejection of unsupported inputs.

## M03 runtime capability acceptance evidence

Run #1209 executed a mission-authorized M10→M16 component graph. The versioned registry covered 27 registered adapters and 55 declared capabilities; registry SHA-256: `14a3973221ccf0c7da57f74a8401689d9a9c9bddbe6693a1146a3b5245740258`. M03 resolved `python-bytecode@1` from M10 to M16 through dependency ancestry and validated the source/target JSON Pointer prefixes. M10 compiled a real Python source module; M16 packaged the resulting bytecode.

- Resolution: `RESOLVED`; capability status: `SATISFIED`.
- Execution: `PASS`; order: M10 → M16.
- Package SHA-256: `ed1176fa230db5fbf69aa71c92c827bb4914fcb99e14a3e8dd11990853ed4195`.
- M03 execution receipt SHA-256: `8b671513dddf1b2a3707a02ad5fd26306cea1624b6b5f34fe64994dc48a4bfad`.
- Evidence artifact `uf-m03-live-capability-resolution`, SHA-256: `7294746eddd6c889e3872b258d4f6c141667ecb4a6d7d2e6d5f7de0a7891f8dd`.

Scope limitation: the registry currently exposes domain result capabilities for all 27 adapters, but the M10→M16 edge is the only field-level cross-engine handoff executed and accepted by this evidence. Remaining edges require explicit input/output contracts and their own live tests. Independent validation and certification remain NOT_PERFORMED / NOT_CERTIFIED.
