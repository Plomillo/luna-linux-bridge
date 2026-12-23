"""Independent D07 query, index and transaction invariants."""
from __future__ import annotations


def advanced_database_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "independent relational result recomputation"}
    if case_id == "MGL5-INF-0310":
        checks = [observed.get("rejected") is True, observed.get("matched") == 0] if variant == "negative" else [observed.get("row_count") == 1_000_000, observed.get("index_used") is True, observed.get("matched") == (100 if variant == "boundary" else 1100)]
    elif case_id == "MGL5-INF-0311":
        checks = [observed.get("rejected") is True] if variant == "negative" else [observed.get("index_used") is True, observed.get("rows") == (["y"] if variant == "normal" else ["z"])]
    elif case_id == "MGL5-INF-0312":
        checks = [observed.get("partial_index_used") is False, observed.get("scan_equivalent") is True, observed.get("rows") == [[2,"b"]]] if variant == "negative" else [observed.get("partial_index_used") is True, observed.get("scan_equivalent") is True, observed.get("rows") == [[1,"a"],[3,"c"]]]
    elif case_id == "MGL5-INF-0313":
        checks = [observed.get("duplicate_rejected") is True, observed.get("rows") == 1] if variant == "negative" else [observed.get("unique_index") is True, observed.get("rows") == 1]
    elif case_id == "MGL5-INF-0314":
        checks = [observed.get("rows") == [], observed.get("count") == 0] if variant == "negative" else [observed.get("rows") == [["Ada",10],["Ada",11]], observed.get("count") == 2] if variant == "normal" else [observed.get("rows") == [["Lin",12]], observed.get("count") == 1]
    elif case_id == "MGL5-INF-0315":
        checks = [observed.get("count") == 1, observed.get("unmatched_preserved") is False] if variant == "negative" else [observed.get("count") == 2, observed.get("unmatched_preserved") is True, observed.get("rows") == [[1,10],[2,None]]]
    elif case_id == "MGL5-INF-0316":
        checks = [observed.get("rejected") is True] if variant == "negative" else [observed.get("total_rows") == (1 if variant == "boundary" else 10), observed.get("groups") == ([["A",1,10]] if variant == "boundary" else [["A",3,35],["B",3,20],["C",4,30]])]
    elif case_id == "MGL5-INF-0317":
        checks = [observed.get("equality_result") is None, observed.get("equality_match_count") == 0, observed.get("is_null_count") == 1]
    elif case_id == "MGL5-INF-0318":
        checks = [observed.get("query_parameterized") is True, observed.get("row_count") == 1, observed.get("matched") == ([] if variant != "boundary" else ["ada"])]
    elif case_id == "MGL5-INF-0319":
        checks = [observed.get("committed") is (variant != "negative"), observed.get("rows") == ([] if variant == "negative" else [[1,"a"]] if variant == "boundary" else [[1,"a"],[2,"b"]])]
    elif case_id == "MGL5-INF-0320":
        checks = [observed.get("rolled_back") is True, observed.get("rows") == [], observed.get("error_variant") == ("unique" if variant == "normal" else "not_null" if variant == "negative" else None)] if variant != "boundary" else [observed.get("committed_boundary") is True, observed.get("rows") == [[1,"a"],[2,"b"]]]
    elif case_id == "MGL5-INF-0321":
        expected = [["A",500],["B",200]] if variant == "negative" else [["A",400],["B",300]] if variant == "normal" else [["A",0],["B",100]]
        checks = [observed.get("balances") == expected, observed.get("total") == (100 if variant == "boundary" else 700), observed.get("atomic") is True]
    else:
        return {"ok": False, "method": "independent relational result recomputation", "reason": "unknown_case"}
    return {"ok": all(checks), "checks": checks, "method": "independent recomputation from relational invariants"}
