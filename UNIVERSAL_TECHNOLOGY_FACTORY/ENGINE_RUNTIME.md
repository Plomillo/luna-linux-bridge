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

Every engine has a distinct contract. The dispatcher does not pretend to perform the engine's domain work: it produces an auditable work order for a later execution adapter.

## State and safety boundary

| Property | State |
|---|---|
| Registered engine contracts | 27/27 |
| Planning/dispatch adapters | 27/27 implemented |
| Limited deterministic processors | M01–M03 implemented; M04–M27 pending |
| General domain execution engines | Not implemented |
| Arbitrary command execution | Not authorized |
| Execution isolation | Not implemented |
| Product validation | Not provided by dispatch |
| Certification | Not certified |

Every work order has dispatch_mode=WORK_ORDER_ONLY, execution_authorized=false and certification_status=NOT_CERTIFIED. This implementation does not build an OS, train a model, compile a language, repair a product, render media, or certify any result.

## Verification

tests/test_engine_runtime.py checks exact M01–M27 registry coverage; input/output contracts and lifecycle states; dispatch for all 27 engines; rejection of unknown IDs, invalid mission IDs and missing/empty fields; deterministic ordering and fail-closed batch validation.

M01–M03 now have bounded deterministic processors documented in [ENGINE_PROCESSORS_M01_M03.md](ENGINE_PROCESSORS_M01_M03.md). M01 performs lexical normalization and heuristic ambiguity flags; M02 decomposes objectives and emits unverified acceptance gates; M03 validates dependency graphs, topologically orders components and checks exact-match declared capabilities. These are limited processors, not general semantic reasoning, architecture synthesis or package resolution. M04–M27 remain dispatch-only.\n\nThe next implementation layer is to deepen M01–M03 with stronger domain semantics and implement M04–M27 processors, each with isolated toolchains where needed, resource controls, evidence capture and independent validation. No engine may transition to operational/certified solely because its dispatch adapter exists.
