"""Source-bound D03 engineering executable plans."""
from __future__ import annotations

CASES = [
    {"case_id":"MGL5-INF-0131","capability_id":"race_counter","arguments":{"threads":8,"increments":100,"repetitions":100},"fixture_provenance":"Source literals 8 threads and 100 repetitions; 100 increments per thread are a deterministic fixture parameter."},
    {"case_id":"MGL5-INF-0132","capability_id":"deadlock_probe","arguments":{"timeout_seconds":0.05},"fixture_provenance":"Source requires inverse lock order in a sandbox; deterministic two-lock wait-for cycle is constructed without leaving a blocked thread."},
    {"case_id":"MGL5-INF-0133","capability_id":"mutex_section","arguments":{"workers":8,"iterations":100},"fixture_provenance":"Source specifies mutex-protected critical section; worker and iteration counts are declared fixture choices."},
    {"case_id":"MGL5-INF-0134","capability_id":"atomic_counter","arguments":{"workers":8,"increments":1000},"fixture_provenance":"Source specifies atomic counter; worker and increment counts are declared fixture choices."},
    {"case_id":"MGL5-INF-0135","capability_id":"producer_consumer","arguments":{"messages":10000,"queue_capacity":7},"fixture_provenance":"Source literal 10,000 messages; bounded queue capacity 7 is a declared fixture choice."},
    {"case_id":"MGL5-INF-0136","capability_id":"immutable_sharing","arguments":{"readers":8,"values":[1,2,3,5,8,13]},"fixture_provenance":"Source specifies immutable shared structure; reader count and integer tuple are explicit fixture choices."},
    {"case_id":"MGL5-INF-0137","capability_id":"api_contract","arguments":{"payload":{"name":"Luna Test","email":"luna@example.test"}},"fixture_provenance":"Source requires mandatory fields and defined HTTP codes; minimal successful payload is synthetic."},
    {"case_id":"MGL5-INF-0138","capability_id":"idempotent_operation","arguments":{"key":"MGL5-INF-0138-key","payload":{"operation":"create","value":7},"repeats":2},"fixture_provenance":"Source requires duplicate submission with idempotency key; key and payload are synthetic."},
    {"case_id":"MGL5-INF-0139","capability_id":"paginate","arguments":{"total":237,"page_size":100},"fixture_provenance":"Source literal page size 100; total 237 is selected to exercise full and partial pages."},
    {"case_id":"MGL5-INF-0140","capability_id":"validate_inputs","arguments":{"values":[None,"",17,"x"*17,"valid"]},"fixture_provenance":"Source explicitly names null, empty, wrong type and over-limit inputs; maximum length 16 is a declared contract fixture."},
    {"case_id":"MGL5-INF-0141","capability_id":"sql_parameterization","arguments":{"payload":"' OR 1=1 --"},"fixture_provenance":"Source literal SQL injection string; SQLite in-memory database is isolated test fixture."},
    {"case_id":"MGL5-INF-0143","capability_id":"refactor_equivalence","arguments":{"count":100,"seed":143},"fixture_provenance":"Source literal 100 reference cases; deterministic seed 143 is fixture metadata."},
    {"case_id":"MGL5-INF-0144","capability_id":"modular_design","arguments":{"values":[3,5,8,13]},"fixture_provenance":"Source requires separation of business logic and persistence; injected in-memory repository and values are synthetic."},
    {"case_id":"MGL5-INF-0145","capability_id":"mutation_suite","arguments":{"variant":"standard"},"fixture_provenance":"Source literals 20 known cases and two mutations; mutation operators are explicitly declared fixture definitions."},
    {"case_id":"MGL5-INF-0146","capability_id":"integration_flow","arguments":{"name":"Luna Integration","email":"integration@example.test"},"fixture_provenance":"Source requires API, service and ephemeral database; all user data are synthetic."},
    {"case_id":"MGL5-INF-0147","capability_id":"acceptance_user","arguments":{"name":"Ada Test","email":"ada@example.test","consent":True},"fixture_provenance":"Source requires Given/When/Then for fictitious user registration; payload is synthetic."},
    {"case_id":"MGL5-INF-0148","capability_id":"fuzz_parser","arguments":{"iterations":10000,"seed":148},"fixture_provenance":"Source literal 10,000 generated inputs; deterministic seed 148 makes the run reproducible."},
    {"case_id":"MGL5-INF-0149","capability_id":"mutation_detection","arguments":{"mutant_delta":1},"fixture_provenance":"Source requires arithmetic mutation detection; multiply-by-two reference and +1 mutant are explicit synthetic fixture."},
    {"case_id":"MGL5-INF-0150","capability_id":"reproducible_build","arguments":{"source_text":"def calculate(x):\n    return x * 2\n","commit_id":"fixture-commit-0150"},"fixture_provenance":"Source requires same commit in two equivalent environments; deterministic source snapshot and commit label are fixture inputs."},
]
