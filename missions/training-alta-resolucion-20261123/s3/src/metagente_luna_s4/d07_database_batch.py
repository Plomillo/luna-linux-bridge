"""Source-bound D07 relational schema and integrity-constraint plans."""
from __future__ import annotations

CASES = [
    {"case_id":"MGL5-INF-0301","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0301","variant":"normal","fixture":{"seed":301}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: relational Cliente/Pedido schema; source specifies table roles and primary-key relation"},
    {"case_id":"MGL5-INF-0302","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0302","variant":"normal","fixture":{"seed":302,"phones":["111","222"]}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: atomic phone rows derived from the source's multivalue-cell normalization operation"},
    {"case_id":"MGL5-INF-0303","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0303","variant":"normal","fixture":{"seed":303,"composite_key":["alumno_id","curso_id"]}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: two-column composite key, source literal 2"},
    {"case_id":"MGL5-INF-0304","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0304","variant":"normal","fixture":{"seed":304,"normal_form":3}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: postal-code/city transitive dependency, source literal 3"},
    {"case_id":"MGL5-INF-0305","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0305","variant":"normal","fixture":{"seed":305,"duplicate_id":1}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: duplicate primary-key insertion"},
    {"case_id":"MGL5-INF-0306","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0306","variant":"normal","fixture":{"seed":306,"missing_customer_id":999}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: foreign-key reference to absent parent"},
    {"case_id":"MGL5-INF-0307","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0307","variant":"normal","fixture":{"seed":307,"email":"a@example.invalid"}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: duplicate value under UNIQUE constraint"},
    {"case_id":"MGL5-INF-0309","capability_id":"d07_database_probe","arguments":{"case_id":"MGL5-INF-0309","variant":"normal","fixture":{"seed":309,"value":None}},"fixture_provenance":"SOURCE_AUTHORIZED_TYPED_FIXTURE: NULL in a NOT NULL column"},
]
