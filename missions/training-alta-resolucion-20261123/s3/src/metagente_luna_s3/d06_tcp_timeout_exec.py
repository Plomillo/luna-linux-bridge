"""Blocking TCP connect probe for MGL5-INF-0266.

The contractual timeout budget is unlimited. 0 is a contract sentinel only;
Python sockets must be configured with settimeout(None), never settimeout(0).
The worker does not impose an application deadline. A kernel TCP error is
recorded distinctly from application timeout or explicit local close.
"""
from __future__ import annotations

import errno
import hashlib
import os
import signal
import socket
import time

CASE_ID = "MGL5-INF-0266"

class ExplicitSocketClosure(Exception):
    """Raised only when the external host controller explicitly closes the pending probe."""

def _external_close_signal(_signum, _frame):
    raise ExplicitSocketClosure("external controller requested socket closure")


def tcp_timeout_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id != CASE_ID or variant not in {"normal", "negative", "boundary"}:
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "unsupported_tcp_timeout_fixture"}
    seed = fixture.get("seed")
    budget = fixture.get("timeout_budget")
    mode = fixture.get("timeout_mode")
    target_mode = fixture.get("target_mode")
    if seed != 266 or isinstance(seed, bool):
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "fixture_seed_invalid"}
    if budget != 0 or isinstance(budget, bool) or mode != "UNLIMITED":
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "timeout_budget_must_be_unlimited_zero_sentinel"}
    expected_target = {"normal": "FILTERED", "negative": "CLOSED", "boundary": "LISTENING"}[variant]
    if target_mode != expected_target:
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "target_mode_mismatch"}

    host = os.environ.get("MGL5_TCP_SERVER_HOST", "")
    server_port_text = os.environ.get("MGL5_TCP_SERVER_PORT", "")
    target_port_text = os.environ.get("MGL5_TCP_TARGET_PORT", "")
    if host != "server" or not server_port_text.isdecimal() or not target_port_text.isdecimal():
        raise RuntimeError("internal TCP timeout endpoint environment is incomplete")
    server_port, target_port = int(server_port_text), int(target_port_text)
    if not (1024 <= server_port <= 65535 and 1024 <= target_port <= 65535):
        raise RuntimeError("TCP timeout fixture port outside valid range")
    if variant == "negative" and target_port == server_port:
        raise RuntimeError("negative control must target a closed port")
    if variant != "negative" and target_port != server_port:
        raise RuntimeError("normal/boundary control must target the isolated server port")

    payload = hashlib.sha256(b"FX-MGL5-INF-0266:266").digest()[:1 if variant == "boundary" else 32]
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Contract sentinel 0 means unlimited; Python's 0.0 means NONBLOCKING.
    # Therefore explicitly select blocking mode and verify it before connect.
    client.settimeout(None)
    if client.gettimeout() is not None or client.getblocking() is not True:
        client.close()
        raise RuntimeError("socket is not in blocking/no-application-timeout mode")

    started = time.monotonic()
    connected = False
    connection_completed = False
    echoed = b""
    connect_error = None
    connect_errno = None
    connect_error_text = None
    explicit_close_requested = False
    socket_close_reason = None
    previous_sigusr1 = signal.getsignal(signal.SIGUSR1)
    signal.signal(signal.SIGUSR1, _external_close_signal)
    try:
        try:
            # No deadline is set. The call remains blocked until TCP completes,
            # the kernel reports its own result, or the host sends SIGUSR1.
            client.connect((host, target_port))
            connected = True
            if variant == "boundary":
                client.sendall(payload)
                echoed = client.recv(4096)
                connection_completed = echoed == payload
            else:
                connection_completed = False
        except ExplicitSocketClosure:
            explicit_close_requested = True
            socket_close_reason = "EXPLICIT_EXTERNAL_CONTROLLER_SIGUSR1"
        except OSError as exc:
            connect_error = type(exc).__name__
            connect_errno = exc.errno
            connect_error_text = str(exc)
            socket_close_reason = "KERNEL_TCP_RESULT"
    finally:
        signal.signal(signal.SIGUSR1, previous_sigusr1)
        client.close()
        if socket_close_reason is None:
            socket_close_reason = "EXPLICIT_WORKER_CLOSE_AFTER_CONNECTION_RESULT"
    elapsed_ms = round((time.monotonic() - started) * 1000, 3)
    kernel_timeout = connect_errno == errno.ETIMEDOUT
    refused = connect_errno == errno.ECONNREFUSED
    return {
        "case_id": case_id,
        "variant": variant,
        "seed": seed,
        "timeout_budget": 0,
        "timeout_mode": "UNLIMITED",
        "application_timeout_applied": False,
        "socket_timeout_seconds": None,
        "socket_blocking": True,
        "connected": connected,
        "connection_completed": connection_completed,
        "connect_error": connect_error,
        "connect_errno": connect_errno,
        "connect_error_text": connect_error_text,
        "kernel_tcp_timeout": kernel_timeout,
        "connection_refused": refused,
        "explicit_close_requested": explicit_close_requested,
        "socket_close_reason": socket_close_reason,
        "payload_size_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "echo_sha256": hashlib.sha256(echoed).hexdigest() if echoed else None,
        "payload_echoed": echoed == payload if variant == "boundary" else False,
        "elapsed_ms": elapsed_ms,
        "server_host": host,
        "server_port": server_port,
        "target_port": target_port,
        "external_network_used": False,
        "application_deadline": None,
    }


def serve_once(bind_host: str, port: int) -> int:
    """One-connection endpoint for the isolated boundary control."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((bind_host, port))
        listener.listen(1)
        print(f"READY {port}", flush=True)
        connection, _peer = listener.accept()
        with connection:
            payload = connection.recv(4096)
            if payload:
                connection.sendall(payload)
        return 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", action="store_true")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    if not args.server or args.port is None:
        parser.error("module is only executable in --server mode with --port")
    raise SystemExit(serve_once(args.bind, args.port))
