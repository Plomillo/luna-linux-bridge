"""Loopback-only TCP refusal probe for source case INF-0265."""
from __future__ import annotations

import socket
import time


def tcp_refused_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id != "MGL5-INF-0265" or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_tcp_fixture"}
    timeout = float(fixture.get("timeout_seconds", 0.2))
    if not 0.05 <= timeout <= 1.0:
        return {"rejected": True, "reason": "invalid_timeout"}
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    host, port = listener.getsockname()
    if variant != "negative":
        listener.close()
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.settimeout(timeout)
    started = time.monotonic()
    connected = False
    error = None
    try:
        client.connect((host, port))
        connected = True
    except OSError as exc:
        error = "ECONNREFUSED" if isinstance(exc, ConnectionRefusedError) else type(exc).__name__
    finally:
        client.close()
        listener.close()
    return {
        "case_id": case_id, "variant": variant, "connected": connected,
        "connect_error": error, "elapsed_ms": round((time.monotonic()-started)*1000, 3),
        "loopback_only": host == "127.0.0.1", "external_network_used": False,
        "target": host, "port": port, "timeout_seconds": timeout,
    }
