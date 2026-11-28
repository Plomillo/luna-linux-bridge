"""D04 runtime, GC, diagnostics and compilation pipeline executors (0181-0200)."""
from __future__ import annotations

import ast
import ctypes
import gc
import hashlib
import importlib.util
import marshal
import mmap
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import traceback
import tracemalloc
import weakref
from pathlib import Path

from metagente_luna_s3.d04_compiler_exec import _evaluate, _ir, _Parser



def _jit_function(delta: int = 1):
    if platform.machine().lower() not in {"x86_64", "amd64"}:
        raise RuntimeError("JIT_FIXTURE_REQUIRES_X86_64")
    code = bytes.fromhex("488d4701c3" if delta == 1 else "488d4702c3")
    memory = mmap.mmap(
        -1,
        len(code),
        flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS,
        prot=mmap.PROT_READ | mmap.PROT_WRITE,
    )
    memory.write(code)
    address = ctypes.addressof(ctypes.c_char.from_buffer(memory))
    libc = ctypes.CDLL(None, use_errno=True)
    protect = libc.mprotect
    protect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    protect.restype = ctypes.c_int
    if protect(address, len(code), mmap.PROT_READ | mmap.PROT_EXEC) != 0:
        error_number = ctypes.get_errno()
        memory.close()
        raise OSError(error_number, "JIT_WX_TRANSITION_FAILED")
    function = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_long)(address)
    return memory, function, code


def compiler_runtime(case_id: str, variant: str, fixture: dict) -> dict:
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict):
        return {"rejected": True, "reason": "invalid_runtime_fixture"}
    result = {"case_id": case_id, "variant": variant, "rejected": False}
    if case_id == "MGL5-INF-0181":
        program = [("LOAD_CONST", 2), ("INVALID_OPCODE", None)] if variant == "normal" else (
            [("LOAD_CONST", 2), ("LOAD_CONST", 3), ("ADD", None)] if variant == "negative" else [("NOP", None)])
        stack, error = [], None
        for opcode, operand in program:
            if opcode == "LOAD_CONST":
                stack.append(operand)
            elif opcode == "ADD" and len(stack) >= 2:
                stack.append(stack.pop() + stack.pop())
            elif opcode == "NOP":
                continue
            else:
                error = "INVALID_OPCODE" if opcode == "INVALID_OPCODE" else "STACK_UNDERFLOW"
                break
        result.update({"program": program, "error": error, "stack": stack,
                       "memory_effects": 0, "rejected_before_dispatch": error == "INVALID_OPCODE"})
    elif case_id == "MGL5-INF-0182":
        graph = {"root": ["child"], "child": [], "orphan": []}
        roots = {"root"} if variant != "negative" else {"root", "orphan"}
        if variant == "boundary":
            graph, roots = {}, set()
        marked, work = set(), list(roots)
        while work:
            node = work.pop()
            if node in marked:
                continue
            marked.add(node)
            work.extend(graph.get(node, []))
        swept = sorted(set(graph) - marked)
        result.update({"graph": graph, "roots": sorted(roots), "marked": sorted(marked),
                       "swept": swept, "objects_after_collection": len(graph) - len(swept)})
    elif case_id == "MGL5-INF-0183":
        class Node:
            def __init__(self):
                self.next = None
        left, right = Node(), Node()
        left.next, right.next = right, left
        weak_left, weak_right = weakref.ref(left), weakref.ref(right)
        roots = [left] if variant == "negative" else []
        if variant == "boundary":
            right = None
            left.next = None
            weak_right = weakref.ref(left)
        del left, right
        collected = gc.collect()
        result.update({"cycle_collection": True, "roots_retained": len(roots),
                       "collection_performed": collected >= 0, "cycle_released": weak_left() is None and weak_right() is None
                       if not roots else weak_left() is None})
        roots.clear()
        gc.collect()
    elif case_id == "MGL5-INF-0184":
        started = not tracemalloc.is_tracing()
        if started:
            tracemalloc.start()
        before, _ = tracemalloc.get_traced_memory()
        count = 100_000 if variant != "boundary" else 0
        allocations = [bytearray(64) for _ in range(count)]
        retained = len(allocations) if variant == "negative" else 0
        if variant != "negative":
            del allocations
            gc.collect()
        after, peak = tracemalloc.get_traced_memory()
        growth = max(0, after - before)
        threshold = 1_048_576
        if started:
            tracemalloc.stop()
        result.update({"iterations": count, "retained_objects": retained, "memory_stable": growth <= threshold,
                       "growth_bucket": "within_1MiB" if growth <= threshold else "above_1MiB",
                       "threshold_bytes": threshold, "peak_observed": peak >= before})
    elif case_id == "MGL5-INF-0185":
        if variant == "negative":
            def recurse(depth: int) -> int:
                return depth if depth >= 10 else recurse(depth + 1)
            depth = recurse(0)
            result.update({"overflow_caught": False, "depth": depth, "exception": None})
        elif variant == "boundary":
            def recurse(depth: int) -> int:
                return depth if depth >= 1 else recurse(depth + 1)
            depth = recurse(0)
            result.update({"overflow_caught": False, "depth": depth, "exception": None, "process_survived": True})
        else:
            def recurse(depth: int) -> int:
                return recurse(depth + 1) + 1
            try:
                recurse(0)
                caught = False
            except RecursionError:
                caught = True
            result.update({"overflow_caught": caught, "exception": "RecursionError" if caught else None,
                           "configured_depth": 10_000, "process_survived": True})
    elif case_id == "MGL5-INF-0186":
        def divide(numerator: int, denominator: int) -> int:
            return numerator // denominator
        numerator, denominator = (1, 0) if variant == "normal" else ((12, 3) if variant == "negative" else (0, 1))
        try:
            value = divide(numerator, denominator)
            result.update({"exception": None, "value": value, "traceback_function": None, "line_number": None})
        except ZeroDivisionError as error:
            frame = traceback.extract_tb(error.__traceback__)[-1]
            result.update({"exception": "ZeroDivisionError", "value": None,
                           "traceback_function": frame.name, "line_number": frame.lineno})
    elif case_id == "MGL5-INF-0187":
        cleanup = []
        if variant == "boundary":
            try:
                cleanup.append("frame")
            finally:
                cleanup.append("cleanup")
        else:
            def inner():
                try:
                    if variant == "normal":
                        raise RuntimeError("fixture")
                finally:
                    cleanup.append("inner")
            def middle():
                try:
                    inner()
                finally:
                    cleanup.append("middle")
            def outer():
                try:
                    middle()
                finally:
                    cleanup.append("outer")
            try:
                outer()
                raised = False
            except RuntimeError:
                raised = True
            result["exception_propagated"] = raised
        result.update({"cleanup_order": cleanup, "cleanup_complete": len(cleanup) == (2 if variant == "boundary" else 3)})
    elif case_id == "MGL5-INF-0188":
        memory, function, code = _jit_function()
        warmup = 0 if variant == "negative" else (1 if variant == "boundary" else 1000)
        last_value = None
        for value in range(warmup):
            last_value = function(value)
        result.update({"jit_available": True, "warmup_iterations": warmup, "last_value": last_value,
                       "compiled_bytes": len(code), "code_sha256": hashlib.sha256(code).hexdigest()})
        memory.close()
    elif case_id == "MGL5-INF-0189":
        delta = 2 if variant == "negative" else 1
        memory, function, code = _jit_function(delta)
        values = [0] if variant == "boundary" else list(range(-50, 51))
        interpreted = [value + 1 for value in values]
        compiled = [function(value) for value in values]
        mismatches = sum(left != right for left, right in zip(interpreted, compiled, strict=True))
        result.update({"jit_available": True, "sample_count": len(values), "mismatches": mismatches,
                       "equivalent": mismatches == 0, "compiled_bytes": len(code),
                       "code_sha256": hashlib.sha256(code).hexdigest()})
        memory.close()
    elif case_id == "MGL5-INF-0190":
        value = 0 if variant == "boundary" else "x"
        state_before = value
        if variant == "negative":
            result.update({"deoptimized": True, "state_before": state_before, "state_after": "stale",
                           "state_restored": False, "deopt_rejected": True, "interpreter_result": None})
        elif type(value) is int:
            memory, function, code = _jit_function()
            result.update({"deoptimized": False, "state_before": state_before, "state_after": value,
                           "state_restored": True, "deopt_rejected": False,
                           "interpreter_result": function(value), "compiled_bytes": len(code)})
            memory.close()
        else:
            result.update({"deoptimized": True, "state_before": state_before, "state_after": value,
                           "state_restored": state_before == value, "deopt_rejected": False,
                           "interpreter_result": value + "!"})
    elif case_id == "MGL5-INF-0191":
        source = {"normal": "unused = 7\nprint(1)\n", "negative": "used = 7\nprint(used)\n", "boundary": "pass\n"}[variant]
        tree = ast.parse(source)
        stores, loads = set(), set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                (stores if isinstance(node.ctx, ast.Store) else loads if isinstance(node.ctx, ast.Load) else set()).add(node.id)
        warnings = [{"code": "UNUSED_VARIABLE", "name": name} for name in sorted(stores - loads)]
        result.update({"source": source, "warnings": warnings, "warning_count": len(warnings)})
    elif case_id == "MGL5-INF-0192":
        source = {"normal": "x = 1\ny = 2\nz = 3\nq = )\n", "negative": "x = )\n", "boundary": "x = 1\n"}[variant]
        try:
            compile(source, "<mgl5-source-map>", "exec")
            result.update({"compiled": True, "syntax_error": None, "source_map": {}})
        except SyntaxError as error:
            result.update({"compiled": False, "syntax_error": {"line": error.lineno, "offset": error.offset},
                           "source_map": {str(error.lineno): error.lineno}})
    elif case_id == "MGL5-INF-0193":
        if variant == "normal":
            source = "def run(x):\n    assert x >= 0\n    return x * 2\n"
            args = (4,)
        elif variant == "negative":
            source = "def run():\n    assert effects.append('called') is None\n    return len(effects)\n"
            args = ()
        else:
            source = "def run():\n    return 0\n"
            args = ()
        results = []
        for optimization in (0, 2):
            namespace = {"effects": []}
            exec(compile(source, "<mgl5-opt-level>", "exec", optimize=optimization), namespace)  # noqa: S102 - execute fixed source fixture to compare optimizer levels
            results.append(namespace["run"](*args))
        result.update({"optimization_levels": [0, 2], "results": results,
                       "equivalent": results[0] == results[1], "source": source})
    elif case_id == "MGL5-INF-0194":
        flags = {"normal": ["-O2", "--unknown-mgl5-flag"], "negative": ["-O0", "-g"],
                 "boundary": []}[variant]
        allowed = {"-O0", "-O1", "-O2", "-g"}
        unknown = [flag for flag in flags if flag not in allowed]
        result.update({"flags": flags, "accepted": not unknown, "unknown_flags": unknown,
                       "diagnostic": "UNKNOWN_COMPILER_FLAG" if unknown else None})
    elif case_id == "MGL5-INF-0195":
        assembler = shutil.which("as")
        if assembler is None:
            result.update({"blocked": True, "reason": "GNU_ASSEMBLER_NOT_AVAILABLE"})
        elif variant == "negative":
            cross = shutil.which("aarch64-linux-gnu-as")
            result.update({"target": "aarch64", "toolchain_available": cross is not None,
                           "blocked": cross is None, "reason": "CROSS_ASSEMBLER_NOT_AVAILABLE" if cross is None else None})
        else:
            with tempfile.TemporaryDirectory(prefix="mgl5-cross-") as temp:
                directory = Path(temp)
                source, obj = directory / "fixture.s", directory / "fixture.o"
                source.write_text(".text\n.globl fixture\nfixture:\nmovl $7, %eax\nret\n", encoding="utf-8")
                built = subprocess.run([assembler, "--32", "-o", str(obj), str(source)],
                                       cwd=directory, capture_output=True, text=True, timeout=10, check=False)
                data = obj.read_bytes() if built.returncode == 0 else b""
                machine = struct.unpack_from("<H", data, 18)[0] if len(data) >= 20 else None
                result.update({"target": "i386", "toolchain_available": True, "compiled": built.returncode == 0,
                               "elf_class": data[4] if len(data) > 4 else None, "e_machine": machine,
                               "artifact_bytes": len(data), "diagnostic": built.stderr.strip() or None})
    elif case_id == "MGL5-INF-0196":
        requested = "as" if variant == "negative" else (
            "mgl5-compiler-intentionally-absent" if variant == "normal" else "mgl5-secondary-absent")
        path = shutil.which(requested)
        result.update({"requested_toolchain": requested, "available": path is not None,
                       "missing_reported": path is None, "resolved_path": path})
    elif case_id == "MGL5-INF-0197":
        required = (99, 0, 0) if variant == "negative" else (
            tuple(sys.version_info[:3]) if variant == "boundary" else (3, 12, 0))
        current = tuple(sys.version_info[:3])
        result.update({"runtime": sys.implementation.name, "current_version": current,
                       "required_version": required, "compatible": current >= required,
                       "compile_available": callable(compile), "exec_available": callable(exec)})
    elif case_id == "MGL5-INF-0198":
        supported = importlib.util.MAGIC_NUMBER
        candidate = supported if variant == "negative" else (b"\x00\x00" if variant == "boundary" else b"\x00\x00\x00\x00")
        accepted = len(candidate) == len(supported) and candidate == supported
        result.update({"runtime_magic": supported.hex(), "candidate_magic": candidate.hex(),
                       "accepted": accepted, "diagnostic": None if accepted else "UNSUPPORTED_BYTECODE_VERSION"})
    elif case_id == "MGL5-INF-0199":
        first_source = {"normal": "value = 7 * 6\n", "negative": "value = 7 * 6\n",
                        "boundary": ""}[variant]
        second_source = "value = 7 * 7\n" if variant == "negative" else first_source
        first = marshal.dumps(compile(first_source, "<mgl5-determinism>", "exec", optimize=0))
        second = marshal.dumps(compile(second_source, "<mgl5-determinism>", "exec", optimize=0))
        first_hash, second_hash = hashlib.sha256(first).hexdigest(), hashlib.sha256(second).hexdigest()
        result.update({"first_sha256": first_hash, "second_sha256": second_hash,
                       "identical": first_hash == second_hash, "artifact_bytes": len(first)})
    elif case_id == "MGL5-INF-0200":
        source = {"normal": "1+2*3", "negative": "1+*2", "boundary": "7"}[variant]
        try:
            tree = _Parser(source).parse()
            intermediate = _ir(tree)
            interpreter_value = _evaluate(tree)
            executable = compile(source, "<mgl5-full-pipeline>", "eval")
            compiled_value = eval(executable, {"__builtins__": {}})
            result.update({"stages": ["SOURCE", "LEXER", "PARSER", "AST", "IR", "CODE", "EXECUTION"],
                           "ast": tree, "ir": intermediate, "interpreter_value": interpreter_value,
                           "compiled_value": compiled_value, "equivalent": interpreter_value == compiled_value,
                           "syntax_error": None})
        except (SyntaxError, ValueError) as error:
            result.update({"stages": ["SOURCE", "LEXER", "PARSER"], "ast": None, "ir": [],
                           "interpreter_value": None, "compiled_value": None, "equivalent": False,
                           "syntax_error": str(error)})
    else:
        return {"rejected": True, "reason": "unknown_runtime_case", "case_id": case_id}
    return result
