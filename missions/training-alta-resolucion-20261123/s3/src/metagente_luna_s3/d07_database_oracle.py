"""Independent result adjudication for the D07 relational database family."""
from __future__ import annotations


def database_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "independent relational invariant recomputation"}
    checks = []
    if case_id == "MGL5-INF-0301":
        if variant == "negative":
            checks = [observed.get("rejected") is True, observed.get("foreign_keys") == 0, observed.get("side_effects") == 0]
        else:
            checks = [observed.get("tables") == ["Cliente", "Pedido"], observed.get("cliente_pk") == 1, observed.get("pedido_pk") == 1, observed.get("foreign_keys") == 1, observed.get("foreign_key_violations") == 0, observed.get("orders") == (0 if variant == "boundary" else 1)]
    elif case_id == "MGL5-INF-0302":
        if variant == "negative":
            checks = [observed.get("rejected") is True, observed.get("atomic") is False, observed.get("multi_value_cell") == "111,222", observed.get("rows") == 1]
        else:
            values = observed.get("values", [])
            checks = [observed.get("atomic") is True, observed.get("rows") == len(values), len(values) == (1 if variant == "boundary" else 2), all(isinstance(v, str) and v for v in values), len(set(values)) == len(values)]
    elif case_id == "MGL5-INF-0303":
        if variant == "negative":
            checks = [observed.get("rejected") is True, observed.get("partial_dependency_detected") is True, observed.get("side_effects") == 0]
        else:
            checks = [observed.get("composite_key") == ["alumno_id", "curso_id"], observed.get("course_attributes_separated") is True, observed.get("rows") == 1]
    elif case_id == "MGL5-INF-0304":
        if variant == "negative":
            checks = [observed.get("rejected") is True, observed.get("transitive_dependency_detected") is True, observed.get("side_effects") == 0]
        else:
            checks = [observed.get("city_separated") is True, observed.get("postal_city_rows") == 1, observed.get("customer_rows") == 1]
    elif case_id == "MGL5-INF-0305":
        if variant == "negative":
            checks = [observed.get("duplicate_rejected") is True, observed.get("rows") == 1, observed.get("original_preserved") is True]
        else:
            checks = [observed.get("primary_key") == 1, observed.get("rows") == 1, observed.get("boundary_id") == 1]
    elif case_id == "MGL5-INF-0306":
        if variant == "negative":
            checks = [observed.get("orphan_rejected") is True, observed.get("rows") == 0, observed.get("foreign_key_violations") == 0]
        else:
            checks = [observed.get("foreign_keys") == 1, observed.get("rows") == (1 if variant == "boundary" else 0), observed.get("foreign_key_violations") == 0]
    elif case_id == "MGL5-INF-0307":
        if variant == "negative":
            checks = [observed.get("duplicate_rejected") is True, observed.get("rows") == 1]
        else:
            checks = [observed.get("unique_indexes") == 1, observed.get("rows") == 1]
    elif case_id == "MGL5-INF-0309":
        if variant == "negative":
            checks = [observed.get("null_rejected") is True, observed.get("rows") == 0]
        else:
            checks = [observed.get("not_null") is True, observed.get("rows") == 1, observed.get("empty_string_accepted") is (variant == "boundary")]
    else:
        return {"ok": False, "method": "independent relational invariant recomputation", "reason": "unknown_case"}
    return {"ok": all(checks), "checks": checks, "method": "independent relational invariant recomputation without executor SQL"}
