# UF Engine Runtime — M01–M27

## Implemented slice

runtime/engine_runtime.py introduces a versioned dispatch contract for every engine in the canonical M01–M27 registry.

For each engine, the runtime declares:
- canonical identifier and responsibility;
- required input fields and declared output fields;
- adapter status, execution status and certification status;
- a deterministic, SHA-256-bound work order.

dispatch_engine(engine_id, context) validates the engine identifier, mission identifier and required non-empty input fields before producing a work order. dispatch_engines(engine_ids, context) validates the complete batch before dispatch, rejects duplicate or unknown IDs, and returns a sorted batch with an integrity hash.

## Invocation example

From the repository root:

```python
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_runtime import dispatch_engine

work_order = dispatch_engine(
    "M01",
    {
        "mission_id": "UF-PROJ-2700",
        "payload": {"request": "Build a cross-platform utility"},
    },
)
print(work_order["work_order_sha256"])
```

Every engine has a distinct contract. The dispatcher produces an auditable work order; it does not perform domain execution. Separately, M01's `process_engine` adapter uses a local TF-IDF/LSA distributional model trained from the checked-in bilingual corpus with a checked-in bilingual labeled corpus, excludes held-out validation records from its prototypes, applies accuracy/coverage gates, and performs local clause-aware cosine classification with per-clause ranking evidence. Model and tokenizer digests are verified before inference. That inference is not execution authorization.

## State and safety boundary

| Property | State |
|---|---|
| Registered engine contracts | 27/27 |
| Planning/dispatch adapters | 27/27 implemented |
| Limited deterministic specification processors | 27/27 implemented |
| Bounded semantic inference | M01 only; local LSA model with held-out corpus validation and no pretrained weights |
| Bounded in-process operations | 27/27 authenticated engine adapters; operations remain domain-bounded |
| General domain execution engines | Not implemented |
| Arbitrary command execution | Not authorized |
| Execution isolation | Not implemented |
| Product validation | Not provided by dispatch |
| Certification | Not certified |

Every work order has dispatch_mode=WORK_ORDER_ONLY, execution_authorized=false and certification_status=NOT_CERTIFIED. This implementation does not build an OS, train a model, compile a language, repair a product, render media, or certify any result.

## Verification

tests/test_engine_runtime.py checks exact M01–M27 registry coverage; input/output contracts and lifecycle states; dispatch for all 27 engines; rejection of unknown IDs, invalid mission IDs and missing/empty fields; deterministic ordering and fail-closed batch validation.

All M01–M27 expose bounded processors documented in [ENGINE_PROCESSORS_M01_M03.md](ENGINE_PROCESSORS_M01_M03.md). M01 additionally performs local multilingual embedding-based semantic inference; all 27 engine IDs have authenticated bounded in-process adapters, with operation scope explicitly limited. The remaining outputs are typed plans, checklists, inventories and specifications. None of these adapters constitutes a full execution engine or certifies a product.

The next implementation layer is full domain execution behind these bounded processors: controlled toolchains, isolated execution, resource limits, evidence capture, reproducible outputs and independent validation. No processor may authorize execution or certification by itself. No engine may transition to operational/certified solely because its dispatch adapter exists.
## Bounded execution layer

A separate execution layer now implements authenticated bounded in-process operations for all 27 engine IDs. It requires explicit mission/engine-scoped approval and returns hash-bound receipts. Unsupported engine execution fails closed. These adapters do not constitute complete specialized product engines and do not provide arbitrary-code isolation for general workloads, full external toolchains or certification. See [ENGINE_EXECUTION.md](ENGINE_EXECUTION.md).
