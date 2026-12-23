"""TCP handshake capability for MGL5-INF-0264.

The client entry point runs inside the restricted worker container.  The
--server entry point runs in a second restricted container on the same
Docker-internal bridge.  Packet proof is attached by the host-side observer
in runner.py; this module never fabricates packet observations.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import socket
import time


CASE_ID = "MGL5-INF-0264"


def _payload(seed: int, size: int) -> bytes:
    material = f"FX-MGL5-INF-0264:{seed}".encode("ascii")
    digest = hashlib.sha256(material).digest()
    return (digest * ((size + len(digest) - 1) // len(digest)))[:size]


def tcp_handshake_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id != CASE_ID or variant not in {"normal", "negative", "boundary"}:
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "unsupported_tcp_fixture"}
    seed = fixture.get("seed")
    timeout = fixture.get("timeout_seconds")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed != 264:
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "fixture_seed_invalid"}
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0.2 <= float(timeout) <= 5.0:
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "fixture_timeout_invalid"}

    host = os.environ.get("MGL5_TCP_SERVER_HOST", "")
    server_port_text = os.environ.get("MGL5_TCP_SERVER_PORT", "")
    target_port_text = os.environ.get("MGL5_TCP_TARGET_PORT", "")
    if host != "server" or not server_port_text.isdecimal() or not target_port_text.isdecimal():
        raise RuntimeError("internal TCP endpoint environment is incomplete")
    server_port = int(server_port_text)
    target_port = int(target_port_text)
    if not (1024 <= server_port <= 65535 and 1024 <= target_port <= 65535):
        raise RuntimeError("internal TCP endpoint port is outside the valid range")
    if variant == "negative" and target_port == server_port:
        raise RuntimeError("negative control must target the deliberately closed fixture port")
    if variant != "negative" and target_port != server_port:
        raise RuntimeError("normal and boundary controls must target the listening fixture port")

    payload = _payload(seed, 1 if variant == "boundary" else 32)
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.settimeout(float(timeout))
    started = time.monotonic()
    connected = False
    connection_completed = False
    connect_error = None
    echoed = b""
    try:
        client.connect((host, target_port))
        connected = True
        if variant != "negative":
            client.sendall(payload)
            client.shutdown(socket.SHUT_WR)
            chunks = []
            while True:
                chunk = client.recv(4096)
                if not chunk:
                    break
                chunks.append(chunk)
            echoed = b"".join(chunks)
            connection_completed = echoed == payload
    except OSError as exc:
        connect_error = type(exc).__name__
    finally:
        client.close()

    return {
        "case_id": case_id,
        "variant": variant,
        "seed": seed,
        "connected": connected,
        "connection_completed": connection_completed,
        "connect_error": connect_error,
        "payload_echoed": echoed == payload if variant != "negative" and connected else False,
        "payload_size_bytes": len(payload),
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "echo_sha256": hashlib.sha256(echoed).hexdigest() if echoed else None,
        "elapsed_ms": round((time.monotonic() - started) * 1000, 3),
        "server_host": host,
        "server_port": server_port,
        "target_port": target_port,
        "external_network_used": False,
    }


def serve_once(bind_host: str, port: int) -> int:
    """Minimal one-connection echo endpoint for the isolated server container."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((bind_host, port))
        listener.listen(1)
        listener.settimeout(25.0)
        print(f"READY {port}", flush=True)
        try:
            connection, _peer = listener.accept()
        except TimeoutError:
            return 124
        with connection:
            connection.settimeout(5.0)
            chunks = []
            while True:
                try:
                    chunk = connection.recv(4096)
                except TimeoutError:
                    return 124
                if not chunk:
                    break
                chunks.append(chunk)
            payload = b"".join(chunks)
            if payload:
                connection.sendall(payload)
            return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", action="store_true")
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    if not args.server or args.port is None:
        parser.error("the module is only executable in --server mode with --port")
    return serve_once(args.bind, args.port)


if __name__ == "__main__":
    raise SystemExit(main())
