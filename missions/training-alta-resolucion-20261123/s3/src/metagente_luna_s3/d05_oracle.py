"""Independent D05 oracle for operating-system probe observations."""
from __future__ import annotations

import os
import platform
from pathlib import Path


def os_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "case and variant identity check"}
    if variant == "negative":
        # Negative inputs are deliberately expected to violate the normal
        # criterion. The independent control adjudicator checks their exact
        # case-specific rejection/contrast fields.
        return {"ok": False, "method": "negative-control deviation from the normal contract"}
    if variant not in {"normal", "boundary"}:
        return {"ok": False, "method": "unknown variant fails closed"}

    if case_id == "MGL5-INF-0201":
        uname = platform.uname()
        source = Path(arguments.get("fixture", {}).get("os_release_path", "/etc/os-release"))
        try:
            release = source.read_text(encoding="utf-8")
        except OSError:
            return {"ok": False, "method": "independent os-release read"}
        ok = (
            observed.get("source_readable") is True
            and observed.get("kernel") == uname.release
            and observed.get("system") == uname.system
            and observed.get("architecture") == uname.machine
            and observed.get("distribution_has_id") == any(line.startswith("ID=") for line in release.splitlines())
        )
        return {"ok": ok, "method": "platform.uname and independent os-release parser"}
    if case_id == "MGL5-INF-0202":
        expected = 0 if variant == "boundary" else 7
        ok = observed.get("pid_observed") is True and observed.get("exit_code") == expected
        return {"ok": ok, "expected_exit_code": expected, "method": "parent-observed subprocess exit status"}
    if case_id == "MGL5-INF-0203":
        ok = observed.get("ready") is True and observed.get("handled") is True and observed.get("return_code") == 0
        return {"ok": ok, "method": "child signal-handler acknowledgement and wait status"}
    if case_id == "MGL5-INF-0204":
        if variant == "boundary":
            ok = observed.get("clean_exit") is True and observed.get("forced") is False and observed.get("return_code") == 0 and observed.get("pid_observed") is True
        else:
            ok = observed.get("ready") is True and observed.get("forced") is True and observed.get("return_code") < 0
        return {"ok": ok, "method": "parent-observed signal termination status"}
    if case_id == "MGL5-INF-0205":
        ok = observed.get("supported") is True and observed.get("reaped") is True and observed.get("proc_entry_removed") is True
        if variant == "normal":
            ok = ok and observed.get("zombie_seen") is True
        if variant == "negative":
            ok = ok and observed.get("wrong_child_rejected") is True
        return {"ok": ok, "method": "procfs state observation, invalid waitpid rejection and reap status"}
    if case_id == "MGL5-INF-0206":
        expected = "" if variant == "boundary" else "616263"
        ok = observed.get("duplicate_valid") is True and observed.get("read_hex") == expected and observed.get("closed_descriptor_rejected") is True
        return {"ok": ok, "method": "independent file-descriptor read and EBADF check"}
    if case_id == "MGL5-INF-0207":
        if variant == "boundary":
            ok = observed.get("one_descriptor") is True and observed.get("closed") is True
        else:
            ok = observed.get("emfile") is True and observed.get("integrity") is True and isinstance(observed.get("limit"), int)
        return {"ok": ok, "method": "RLIMIT_NOFILE child process and file-integrity check"}
    if case_id == "MGL5-INF-0208":
        expected = 0 if variant == "boundary" else 0o640
        ok = observed.get("requested_mode") == expected and observed.get("actual_mode") == expected and observed.get("matches") is True
        return {"ok": ok, "expected_mode": expected, "method": "stat mode bits from isolated temporary file"}
    if case_id == "MGL5-INF-0209":
        expected = 0 if variant == "boundary" else 0o640
        ok = observed.get("actual_mode") == expected and observed.get("matches") is True
        return {"ok": ok, "expected_mode": expected, "method": "stat mode bits after umask restoration"}
    return {"ok": False, "method": "case is not implemented by D05 oracle"}
