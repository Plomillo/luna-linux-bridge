"""Independent D04 backend oracles for cases 0171-0180."""
from __future__ import annotations


def compiler_backend_oracle(arguments: dict, observed: dict) -> dict:
    case_id, variant = arguments["case_id"], arguments["variant"]
    if observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "case_identity_mismatch"}
    ok = False
    if case_id == "MGL5-INF-0171":
        ok = observed.get("array_length") == 8 and observed.get("index") == (8 if variant == "normal" else 9 if variant == "negative" else 7)
        ok = ok and observed.get("out_of_bounds") is (variant != "boundary") and observed.get("read_performed") is (variant == "boundary")
    elif case_id == "MGL5-INF-0172":
        if variant == "negative":
            ok = observed.get("rejected") is True and observed.get("diagnostic") == "SIGNED_INTEGER_OVERFLOW"
        else:
            ok = observed.get("value") == (-128 if variant == "normal" else 127) and observed.get("semantics") == "signed_8_bit_twos_complement"
    elif case_id == "MGL5-INF-0173":
        if observed.get("blocked"):
            ok = False
        elif variant == "negative":
            ok = observed.get("rejected") is True and observed.get("compatible") is False
        else:
            ok = observed.get("compatible") is True and observed.get("return_value") == observed.get("expected") == (0 if variant == "boundary" else 12)
    elif case_id == "MGL5-INF-0174":
        ok = observed.get("detected") is (variant != "negative") and observed.get("link_allowed") is (variant == "negative")
    elif case_id == "MGL5-INF-0175":
        if observed.get("blocked"):
            ok = False
        elif variant == "negative":
            ok = observed.get("resolved") is False and observed.get("link_succeeded") is False and "missing_provider" in observed.get("diagnostic", "")
        else:
            ok = observed.get("resolved") is True and observed.get("exit_code") == observed.get("expected_exit_code") == (0 if variant == "boundary" else 5)
    elif case_id == "MGL5-INF-0176":
        if observed.get("blocked"):
            ok = False
        elif variant == "negative":
            ok = observed.get("link_succeeded") is True and observed.get("symbol") == "defined_symbol" and observed.get("exit_code") == 5
        else:
            ok = observed.get("link_succeeded") is False and observed.get("undefined_symbol_named") is True and observed.get("symbol") in observed.get("diagnostic", "")
    elif case_id == "MGL5-INF-0177":
        if observed.get("blocked"):
            ok = False
        elif variant == "negative":
            ok = observed.get("archive_created") is True and observed.get("link_succeeded") is False and observed.get("symbol_missing") is True
        else:
            ok = observed.get("archive_created") is True and observed.get("link_succeeded") is True and observed.get("exit_code") == observed.get("expected_exit_code") and observed.get("artifact_bytes", 0) > 0
    elif case_id == "MGL5-INF-0178":
        if observed.get("blocked"):
            ok = False
        elif variant == "negative":
            ok = observed.get("dependency_declared") is True and observed.get("resolved") is False and bool(observed.get("diagnostic"))
        else:
            ok = observed.get("dependency_declared") is True and observed.get("resolved") is True and observed.get("return_value") == observed.get("expected") == (0 if variant == "boundary" else 12)
    elif case_id == "MGL5-INF-0179":
        ok = (observed.get("error") == "INVALID_OPCODE" and observed.get("output") == []) if variant == "negative" else (
            observed.get("error") is None and observed.get("output") == ([0] if variant == "boundary" else [5]) and observed.get("stack") == [])
    elif case_id == "MGL5-INF-0180":
        ok = (observed.get("error") == "STACK_UNDERFLOW") if variant == "negative" else (
            observed.get("error") is None and observed.get("stack_balanced") is True
            and observed.get("return_value") == (0 if variant == "boundary" else 13))
    return {"ok": ok, "method": "independent backend contracts and externally observable link/runtime results"}
