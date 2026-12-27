"""Independent adjudication for D04 compiler cases 0151-0170."""
from __future__ import annotations

import hashlib
import json


def compiler_frontend_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments["case_id"]
    variant = arguments["variant"]
    if observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "case_identity_mismatch"}
    ok = False
    if case_id == "MGL5-INF-0151":
        if variant == "normal":
            rows = observed.get("tokens", [])
            ok = [(row["type"], row["lexeme"], row["start"], row["end"]) for row in rows] == [
                ("IDENT", "let", 0, 3), ("IDENT", "x", 4, 5), ("OP", "=", 6, 7),
                ("INT", "42", 8, 10), ("OP", "+", 11, 12), ("INT", "3", 13, 14), ("OP", ";", 14, 15)]
        elif variant == "negative":
            ok = any(row.get("character") == "@" and row.get("code") == "ILLEGAL_CHARACTER" for row in observed.get("diagnostics", []))
        else:
            ok = [row["value"] for row in observed.get("tokens", []) if row["type"] == "INT"] == [0]
    elif case_id == "MGL5-INF-0152":
        strings = observed.get("string_tokens", [])
        if variant == "normal":
            ok = len(strings) == 1 and strings[0]["value"] == 'say "hi"' and not observed.get("diagnostics")
        elif variant == "negative":
            ok = len(strings) == 0 and bool(observed.get("diagnostics"))
        else:
            ok = len(strings) == 1 and strings[0]["value"] == ""
    elif case_id == "MGL5-INF-0153":
        if variant in {"normal", "negative"}:
            ok = len(observed.get("diagnostics", [])) == 1 and observed["diagnostics"][0]["code"] == "ILLEGAL_CHARACTER"
        else:
            ok = observed.get("diagnostics") == []
    elif case_id in {"MGL5-INF-0154", "MGL5-INF-0155", "MGL5-INF-0156"}:
        source = observed.get("source")
        expected_values = {"MGL5-INF-0154": {"normal": 3, "boundary": 1},
                           "MGL5-INF-0155": {"normal": 9, "boundary": 1},
                           "MGL5-INF-0156": {"boundary": 3}}
        if variant in expected_values[case_id]:
            ok = observed.get("value") == expected_values[case_id][variant] and observed.get("syntax_error") is None
        else:
            ok = observed.get("value") is None and isinstance(observed.get("syntax_error"), dict) and observed["syntax_error"]["position"] == len(source)
    elif case_id == "MGL5-INF-0157":
        params = observed.get("parameters", [])
        ok = (len(params) == (2 if variant == "normal" else 2 if variant == "negative" else 1)
              and len(observed.get("parent_child_edges", [])) == len(params) + 1
              and (len(set(params)) == len(params)) == (variant != "negative"))
    elif case_id == "MGL5-INF-0158":
        ok = observed.get("accepted") is (variant == "boundary") and observed.get("code_generated") is (variant == "boundary")
        if variant != "boundary":
            ok = ok and observed.get("diagnostic", {}).get("code") == "UNDECLARED_VARIABLE"
    elif case_id == "MGL5-INF-0159":
        if variant == "normal":
            ok = observed.get("resolved_inside") == 2 and observed.get("resolved_outside") == 1
        elif variant == "negative":
            ok = observed.get("accepted") is False and observed.get("diagnostic") == "UNDECLARED_VARIABLE"
        else:
            ok = observed.get("resolved_inside") == observed.get("resolved_outside") == 1
    elif case_id == "MGL5-INF-0160":
        ok = observed.get("accepted") is (variant == "boundary") and observed.get("policy") == "REJECT_DUPLICATE_IN_SAME_SCOPE"
    elif case_id == "MGL5-INF-0161":
        ok = observed.get("inferred_type") == ("conflict" if variant == "negative" else "integer") and observed.get("accepted") is (variant != "negative")
    elif case_id == "MGL5-INF-0162":
        rows = observed.get("instances", [])
        ok = (len(rows) == 1 and observed.get("accepted") is False) if variant == "negative" else (
            len(rows) == 2 and [(r["input_type"], r["output_type"]) for r in rows] == [("integer", "integer"), ("string", "string")]
            and observed.get("accepted") is True)
    elif case_id == "MGL5-INF-0163":
        ok = (observed.get("compatible", {}).get("accepted") is True
              and observed.get("incompatible", {}).get("accepted") is False
              and observed.get("incompatible", {}).get("conflict") == {"variable": "T", "types": ["integer", "string"]}
              and observed.get("accepted") is True)
    elif case_id == "MGL5-INF-0164":
        ok = (observed.get("value_preserving") is False and observed.get("ir") == []) if variant == "negative" else (
            observed.get("value_preserving") is True and len(observed.get("ir", [])) == (1 if variant == "boundary" else 3))
    elif case_id == "MGL5-INF-0165":
        ok = (observed.get("unique_definitions") is (variant != "negative")
              and observed.get("phi_required_at_merge") is (variant != "boundary")
              and observed.get("phi_present") is (variant == "normal"))
    elif case_id == "MGL5-INF-0166":
        dom = observed.get("dominators", {})
        if variant == "normal":
            ok = dom == {"B0": ["B0"], "B1": ["B0", "B1"], "B2": ["B0", "B2"],
                         "B3": ["B0", "B3"], "B4": ["B0", "B3", "B4"]}
        elif variant == "boundary":
            ok = dom == {"B0": ["B0"], "B1": ["B0", "B1"]}
        else:
            ok = dom.get("B0") == ["B0"] and "B1" in dom
    elif case_id == "MGL5-INF-0167":
        live = observed.get("liveness", {})
        if variant == "normal":
            ok = live.get("B0", {}).get("IN") == ["a"] and live.get("B3", {}).get("OUT") == []
        elif variant == "boundary":
            ok = live == {"B0": {"IN": [], "OUT": []}}
        else:
            ok = "undeclared" in live.get("B3", {}).get("IN", [])
    elif case_id == "MGL5-INF-0168":
        ok = (observed.get("folded") == 10 and observed.get("semantic_preserved") is True) if variant == "normal" else (
            observed.get("semantic_preserved") is False and observed.get("folded") is None) if variant == "negative" else (
            observed.get("folded") == 0 and observed.get("semantic_preserved") is True)
    elif case_id == "MGL5-INF-0169":
        rows = observed.get("optimized", [])
        if variant == "normal":
            ok = [row.get("target") for row in rows if "target" in row] == ["live"] and observed.get("effects_preserved") is True
        elif variant == "negative":
            ok = any(row.get("op") == "print" and row.get("value") == "observable" for row in rows)
        else:
            ok = rows == [] and observed.get("effects_preserved") is True
    elif case_id == "MGL5-INF-0170":
        rows = observed.get("optimized", [])
        if variant == "normal":
            ok = len(rows) == 2 and "reuse" in rows[1]
        elif variant == "negative":
            ok = len(rows) == 2 and "compute" in rows[1]
        else:
            ok = len(rows) == 1 and "compute" in rows[0]
    digest = hashlib.sha256(json.dumps(observed, sort_keys=True, default=str).encode()).hexdigest()
    return {"ok": ok, "method": "independent D04 compiler invariants and structural reference checks",
            "observed_sha256": digest}
