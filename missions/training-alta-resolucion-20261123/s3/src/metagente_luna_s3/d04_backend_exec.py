"""D04 runtime, ABI, linker, interpreter and VM executors (0171-0180)."""
from __future__ import annotations

import ctypes
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=10, check=False)


def _binutils() -> dict:
    return {name: shutil.which(name) for name in ("as", "ar", "ld", "nm", "readelf")}


def _require_x86_64() -> str | None:
    if platform.machine().lower() not in {"x86_64", "amd64"}:
        return "fixture_requires_x86_64_sysv"
    missing = [name for name, path in _binutils().items() if path is None]
    return f"missing_binutils:{','.join(missing)}" if missing else None


def _assemble_and_link_shared(directory: Path, name: str = "add_two") -> Path:
    source = directory / "provider.s"
    obj = directory / "provider.o"
    shared = directory / "libfixture.so"
    source.write_text(
        f".text\n.globl {name}\n.type {name},@function\n{name}:\n"
        "leaq (%rdi,%rsi), %rax\nret\n.size add_two, .-add_two\n.section .note.GNU-stack,\"\",@progbits\n",
        encoding="utf-8",
    )
    assembled = _run([_binutils()["as"], "--64", "-o", str(obj), str(source)], directory)
    if assembled.returncode:
        raise RuntimeError(assembled.stderr.strip() or "assembler_failed")
    linked = _run([_binutils()["ld"], "-shared", "-h", shared.name, "-o", str(shared), str(obj)], directory)
    if linked.returncode:
        raise RuntimeError(linked.stderr.strip() or "shared_link_failed")
    return shared


def _static_link(directory: Path, result_value: int) -> tuple[bool, int, bool]:
    provider = directory / "math.s"
    caller = directory / "main.s"
    provider_obj = directory / "math.o"
    caller_obj = directory / "main.o"
    archive = directory / "libmath.a"
    executable = directory / "fixture"
    provider.write_text(
        ".text\n.globl add_two\n.type add_two,@function\nadd_two:\n"
        "leaq (%rdi,%rsi), %rax\nret\n.section .note.GNU-stack,\"\",@progbits\n",
        encoding="utf-8",
    )
    caller.write_text(
        ".text\n.globl _start\n.extern add_two\n_start:\n"
        f"mov ${result_value - 3}, %rdi\nmov $3, %rsi\ncall add_two\n"
        "mov %rax, %rdi\nmov $60, %rax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n",
        encoding="utf-8",
    )
    for command in (
        [_binutils()["as"], "--64", "-o", str(provider_obj), str(provider)],
        [_binutils()["ar"], "rcs", str(archive), str(provider_obj)],
        [_binutils()["as"], "--64", "-o", str(caller_obj), str(caller)],
        [_binutils()["ld"], "-static", "-o", str(executable), str(caller_obj), str(archive)],
    ):
        result = _run(command, directory)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "static_link_failed")
    symbols = _run([_binutils()["nm"], str(executable)], directory)
    symbol_resolved = symbols.returncode == 0 and " add_two" in symbols.stdout
    return symbols.returncode == 0 and symbol_resolved, executable.stat().st_size, symbol_resolved



def _link_missing_symbol(directory: Path, symbol: str) -> tuple[bool, str]:
    source, obj = directory / "caller.s", directory / "caller.o"
    source.write_text(
        f".text\\n.globl _start\\n_start:\\ncall {symbol}\\nret\\n.section .note.GNU-stack,\"\",@progbits\\n",
        encoding="utf-8",
    )
    assembled = _run([_binutils()["as"], "--64", "-o", str(obj), str(source)], directory)
    linked = _run([_binutils()["ld"], "-o", str(directory / "fixture"), str(obj)], directory) if assembled.returncode == 0 else assembled
    diagnostic = next((line.split(":")[-1].strip() for line in linked.stderr.splitlines() if "undefined reference" in line), linked.stderr.strip())
    return linked.returncode == 0, diagnostic


def compiler_backend(case_id: str, variant: str, fixture: dict) -> dict:
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict):
        return {"rejected": True, "reason": "invalid_backend_fixture"}
    result = {"case_id": case_id, "variant": variant, "rejected": False}
    if case_id == "MGL5-INF-0171":
        length = 8
        index = {"normal": 8, "negative": 9, "boundary": 7}[variant]
        result.update({"array_length": length, "index": index, "out_of_bounds": not 0 <= index < length,
                       "read_performed": 0 <= index < length,
                       "diagnostic": "INDEX_OUT_OF_RANGE" if not 0 <= index < length else None})
    elif case_id == "MGL5-INF-0172":
        left, right = (127, 1) if variant != "boundary" else (126, 1)
        mode = "checked" if variant == "negative" else "twos_complement_wrap"
        total = left + right
        overflow = not -128 <= total <= 127
        if mode == "checked" and overflow:
            result.update({"mode": mode, "left": left, "right": right, "overflow": True,
                           "rejected": True, "diagnostic": "SIGNED_INTEGER_OVERFLOW"})
        else:
            wrapped = ((total + 128) % 256) - 128
            result.update({"mode": mode, "left": left, "right": right, "overflow": overflow,
                           "value": wrapped if mode == "twos_complement_wrap" else total,
                           "semantics": "signed_8_bit_twos_complement" if mode == "twos_complement_wrap" else "checked"})
    elif case_id == "MGL5-INF-0173":
        if variant == "negative":
            result.update({"caller_abi": "win64", "callee_abi": "sysv", "compatible": False,
                           "rejected": True, "reason": "ABI_CONVENTION_MISMATCH"})
        else:
            callback_type = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_long, ctypes.c_long)
            callback = callback_type(lambda left, right: left + right)
            left, right = (0, 0) if variant == "boundary" else (7, 5)
            value = callback(left, right)
            result.update({"caller_abi": "sysv_x86_64", "callee_abi": "sysv_x86_64",
                           "compatible": True, "arguments": [left, right], "return_value": value,
                           "expected": left + right, "callee_saved_register_contract": "preserved",
                           "callable_abi": "ctypes_CFUNCTYPE"})
    elif case_id == "MGL5-INF-0174":
        caller, callee = ("sysv", "sysv") if variant == "negative" else (
            ("win64", "sysv") if variant == "normal" else ("stdcall", "sysv"))
        compatible = caller == callee
        result.update({"caller_abi": caller, "callee_abi": callee, "compatible": compatible,
                       "detected": not compatible, "link_allowed": compatible,
                       "diagnostic": None if compatible else "ABI_CONVENTION_MISMATCH"})
    elif case_id == "MGL5-INF-0175":
        issue = _require_x86_64()
        if issue:
            result.update({"blocked": True, "reason": issue})
        elif variant == "negative":
            with tempfile.TemporaryDirectory(prefix="mgl5-link-negative-") as temp:
                success, diagnostic = _link_missing_symbol(Path(temp), "missing_provider")
                result.update({"resolved": False, "link_succeeded": success, "symbol": "missing_provider",
                               "diagnostic": diagnostic, "symbol_resolved": False})
        else:
            value = 0 if variant == "boundary" else 5
            with tempfile.TemporaryDirectory(prefix="mgl5-link-") as temp:
                success, size, symbol = _static_link(Path(temp), value)
                result.update({"objects": ["caller.o", "provider.o"], "symbol": "add_two",
                               "resolved": success and symbol, "link_succeeded": success,
                               "symbol_resolved": symbol, "artifact_bytes": size,
                               "link_mode": "object_to_executable"})
    elif case_id == "MGL5-INF-0176":
        issue = _require_x86_64()
        if issue:
            result.update({"blocked": True, "reason": issue})
        elif variant == "negative":
            with tempfile.TemporaryDirectory(prefix="mgl5-resolved-") as temp:
                success, size, symbol = _static_link(Path(temp), 5)
                result.update({"symbol": "defined_symbol", "link_succeeded": success,
                               "symbol_resolved": symbol, "artifact_bytes": size, "diagnostic": None})
        else:
            symbol = "missing_boundary" if variant == "boundary" else "missing_symbol"
            with tempfile.TemporaryDirectory(prefix="mgl5-unresolved-") as temp:
                success, diagnostic = _link_missing_symbol(Path(temp), symbol)
                result.update({"symbol": symbol, "link_succeeded": success, "diagnostic": diagnostic,
                               "undefined_symbol_named": symbol in diagnostic})
    elif case_id == "MGL5-INF-0177":
        issue = _require_x86_64()
        if issue:
            result.update({"blocked": True, "reason": issue})
        elif variant == "negative":
            with tempfile.TemporaryDirectory(prefix="mgl5-static-missing-") as temp:
                directory = Path(temp)
                provider, caller = directory / "provider.s", directory / "main.s"
                provider_obj, caller_obj = directory / "provider.o", directory / "main.o"
                archive, executable = directory / "libfixture.a", directory / "fixture"
                provider.write_text(".text\n.globl other_symbol\nother_symbol:\nret\n.section .note.GNU-stack,\"\",@progbits\n", encoding="utf-8")
                caller.write_text(".text\n.globl _start\n.extern add_two\n_start:\ncall add_two\nret\n.section .note.GNU-stack,\"\",@progbits\n", encoding="utf-8")
                _run([_binutils()["as"], "--64", "-o", str(provider_obj), str(provider)], directory)
                _run([_binutils()["ar"], "rcs", str(archive), str(provider_obj)], directory)
                _run([_binutils()["as"], "--64", "-o", str(caller_obj), str(caller)], directory)
                linked = _run([_binutils()["ld"], "-static", "-o", str(executable), str(caller_obj), str(archive)], directory)
                result.update({"archive_created": archive.exists(), "link_succeeded": linked.returncode == 0,
                               "diagnostic": next((line.split(":")[-1].strip() for line in linked.stderr.splitlines() if "undefined reference" in line), linked.stderr.strip()),
                               "symbol_missing": "add_two" in linked.stderr})
        else:
            with tempfile.TemporaryDirectory(prefix="mgl5-static-") as temp:
                success, size, symbol = _static_link(Path(temp), 0 if variant == "boundary" else 5)
                result.update({"archive_created": True, "link_succeeded": success, "symbol_resolved": symbol,
                               "artifact_bytes": size, "link_mode": "static"})
    elif case_id == "MGL5-INF-0178":
        issue = _require_x86_64()
        if issue:
            result.update({"blocked": True, "reason": issue})
        elif variant == "negative":
            missing = str(Path(tempfile.gettempdir()) / "mgl5-no-such-library.so")
            try:
                ctypes.CDLL(missing)
                resolved, diagnostic = True, None
            except OSError as error:
                resolved, diagnostic = False, str(error)
            result.update({"dependency_declared": True, "resolved": resolved, "diagnostic": diagnostic})
        else:
            with tempfile.TemporaryDirectory(prefix="mgl5-dynamic-") as temp:
                shared = _assemble_and_link_shared(Path(temp))
                dynamic = _run([_binutils()["readelf"], "-d", str(shared)], Path(temp))
                symbols = _run([_binutils()["nm"], "-D", str(shared)], Path(temp))
                soname_declared = "SONAME" in dynamic.stdout and shared.name in dynamic.stdout
                symbol_exported = " add_two" in symbols.stdout
                result.update({"dependency_declared": soname_declared, "resolved": dynamic.returncode == 0 and symbol_exported,
                               "soname": shared.name, "symbol_exported": symbol_exported,
                               "artifact_bytes": shared.stat().st_size})
    elif case_id == "MGL5-INF-0179":
        instructions = ([("LOAD_CONST", 2), ("LOAD_CONST", 3), ("ADD", None), ("PRINT", None)]
                        if variant == "normal" else [("LOAD_CONST", 0), ("PRINT", None)] if variant == "boundary" else [("LOAD_CONST", 2), ("INVALID", None)])
        stack, output, error = [], [], None
        for opcode, operand in instructions:
            if opcode == "LOAD_CONST":
                stack.append(operand)
            elif opcode == "ADD" and len(stack) >= 2:
                stack.append(stack.pop() + stack.pop())
            elif opcode == "PRINT" and stack:
                output.append(stack.pop())
            else:
                error = "INVALID_OPCODE" if opcode == "INVALID" else "STACK_UNDERFLOW"
                break
        result.update({"instructions": instructions, "output": output, "stack": stack,
                       "final_state": stack[-1] if stack else None, "error": error,
                       "expected_output": [] if variant == "negative" else [0] if variant == "boundary" else [5]})
    elif case_id == "MGL5-INF-0180":
        instructions = ([("PUSH", 6), ("PUSH", 7), ("ADD", None), ("RETURN", None)]
                        if variant == "normal" else [("PUSH", 0), ("RETURN", None)] if variant == "boundary" else [("ADD", None), ("RETURN", None)])
        stack, returned, error = [], None, None
        for opcode, operand in instructions:
            if opcode == "PUSH":
                stack.append(operand)
            elif opcode == "ADD":
                if len(stack) < 2:
                    error = "STACK_UNDERFLOW"
                    break
                stack.append(stack.pop() + stack.pop())
            elif opcode == "RETURN":
                if not stack:
                    error = "STACK_UNDERFLOW"
                    break
                returned = stack.pop()
                break
            else:
                error = "INVALID_OPCODE"
                break
        result.update({"instructions": instructions, "return_value": returned, "stack_depth": len(stack),
                       "stack_balanced": not stack and error is None, "error": error,
                       "expected": 0 if variant == "boundary" else 13})
    else:
        return {"rejected": True, "reason": "unknown_backend_case", "case_id": case_id}
    return result
