"""Independent runtime and compilation pipeline oracles (0181-0200)."""
from __future__ import annotations


def compiler_runtime_oracle(arguments: dict, observed: dict) -> dict:
    case_id, variant = arguments["case_id"], arguments["variant"]
    if observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "case_identity_mismatch"}
    ok = False
    if case_id == "MGL5-INF-0181":
        ok = observed.get("error") == "INVALID_OPCODE" if variant == "normal" else (
            observed.get("error") is None and observed.get("stack") == [5]) if variant == "negative" else (
            observed.get("error") is None and observed.get("stack") == [])
    elif case_id == "MGL5-INF-0182":
        ok = (observed.get("swept") == ["orphan"] and observed.get("objects_after_collection") == 2) if variant == "normal" else (
            observed.get("swept") == [] and observed.get("objects_after_collection") == 3) if variant == "negative" else (
            observed.get("swept") == [] and observed.get("objects_after_collection") == 0)
    elif case_id == "MGL5-INF-0183":
        ok = (observed.get("cycle_released") is True and observed.get("roots_retained") == 0) if variant != "negative" else (
            observed.get("cycle_released") is False and observed.get("roots_retained") == 1)
    elif case_id == "MGL5-INF-0184":
        ok = (observed.get("iterations") == 100_000 and observed.get("retained_objects") == 0
              and observed.get("memory_stable") is True) if variant == "normal" else (
            observed.get("retained_objects") == 100_000 and observed.get("memory_stable") is False) if variant == "negative" else (
            observed.get("iterations") == 0 and observed.get("memory_stable") is True)
    elif case_id == "MGL5-INF-0185":
        ok = observed.get("overflow_caught") is True and observed.get("exception") == "RecursionError" if variant == "normal" else (
            observed.get("overflow_caught") is False and observed.get("depth") == 10) if variant == "negative" else (
            observed.get("overflow_caught") is False and observed.get("depth") == 1 and observed.get("process_survived") is True)
    elif case_id == "MGL5-INF-0186":
        ok = observed.get("exception") == "ZeroDivisionError" and observed.get("traceback_function") == "divide" if variant == "normal" else (
            observed.get("exception") is None and observed.get("value") == 4) if variant == "negative" else (
            observed.get("exception") is None and observed.get("value") == 0)
    elif case_id == "MGL5-INF-0187":
        ok = observed.get("cleanup_order") == (["inner", "middle", "outer"] if variant != "boundary" else ["frame", "cleanup"])
        if variant == "normal":
            ok = ok and observed.get("exception_propagated") is True
        elif variant == "negative":
            ok = ok and observed.get("exception_propagated") is False
    elif case_id == "MGL5-INF-0188":
        ok = observed.get("jit_available") is True and observed.get("warmup_iterations") == (0 if variant == "negative" else 1 if variant == "boundary" else 1000)
        ok = ok and observed.get("last_value") == (None if variant == "negative" else 1 if variant == "boundary" else 1000)
        ok = ok and observed.get("compiled_bytes") == 5
    elif case_id == "MGL5-INF-0189":
        ok = observed.get("jit_available") is True and observed.get("equivalent") is (variant != "negative")
        ok = ok and observed.get("mismatches") == (101 if variant == "negative" else 0)
        ok = ok and observed.get("sample_count") == (1 if variant == "boundary" else 101)
    elif case_id == "MGL5-INF-0190":
        if variant == "normal":
            ok = observed.get("deoptimized") is True and observed.get("state_restored") is True and observed.get("interpreter_result") == "x!"
        elif variant == "negative":
            ok = observed.get("deoptimized") is True and observed.get("state_restored") is False and observed.get("deopt_rejected") is True
        else:
            ok = observed.get("deoptimized") is False and observed.get("state_restored") is True and observed.get("interpreter_result") == 1
    elif case_id == "MGL5-INF-0191":
        ok = (observed.get("warning_count") == 1 and observed.get("warnings", [{}])[0].get("name") == "unused") if variant == "normal" else (
            observed.get("warning_count") == 0)
    elif case_id == "MGL5-INF-0192":
        ok = (observed.get("compiled") is False and observed.get("syntax_error", {}).get("line") == 4) if variant == "normal" else (
            observed.get("compiled") is False and observed.get("syntax_error", {}).get("line") == 1) if variant == "negative" else (
            observed.get("compiled") is True and observed.get("syntax_error") is None)
    elif case_id == "MGL5-INF-0193":
        ok = observed.get("equivalent") is (variant != "negative") and (
            observed.get("results") == [8, 8] if variant == "normal" else
            observed.get("results") == [1, 0] if variant == "negative" else observed.get("results") == [0, 0])
    elif case_id == "MGL5-INF-0194":
        ok = observed.get("accepted") is (variant != "normal") and (
            observed.get("unknown_flags") == ["--unknown-mgl5-flag"] if variant == "normal" else not observed.get("unknown_flags"))
    elif case_id == "MGL5-INF-0195":
        if variant == "negative":
            ok = observed.get("blocked") is True and observed.get("toolchain_available") is False
        else:
            ok = observed.get("compiled") is True and observed.get("elf_class") == 1 and observed.get("e_machine") == 3 and observed.get("artifact_bytes", 0) > 0
    elif case_id == "MGL5-INF-0196":
        ok = observed.get("missing_reported") is (variant != "negative") and observed.get("available") is (variant == "negative")
    elif case_id == "MGL5-INF-0197":
        ok = observed.get("compatible") is (variant != "negative") and observed.get("compile_available") is True and observed.get("exec_available") is True
    elif case_id == "MGL5-INF-0198":
        ok = observed.get("accepted") is (variant == "negative") and (
            observed.get("diagnostic") is None if variant == "negative" else observed.get("diagnostic") == "UNSUPPORTED_BYTECODE_VERSION")
    elif case_id == "MGL5-INF-0199":
        ok = observed.get("identical") is (variant != "negative") and observed.get("first_sha256") == observed.get("second_sha256") if variant != "negative" else (
            observed.get("identical") is False and observed.get("first_sha256") != observed.get("second_sha256"))
    elif case_id == "MGL5-INF-0200":
        ok = (observed.get("equivalent") is True and observed.get("interpreter_value") == observed.get("compiled_value") == 7
              and observed.get("stages") == ["SOURCE", "LEXER", "PARSER", "AST", "IR", "CODE", "EXECUTION"]) if variant == "normal" else (
            observed.get("syntax_error") is not None and observed.get("equivalent") is False) if variant == "negative" else (
            observed.get("equivalent") is True and observed.get("interpreter_value") == observed.get("compiled_value") == 7)
    return {"ok": ok, "method": "independent runtime, memory, exception, bytecode and pipeline invariants"}
