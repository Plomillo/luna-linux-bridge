"""Local TCP failover, RTO measurement and SQLite recovery for D12 INF-0578..0580."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


class _NodeHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = self.server.response_body
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def _start_node(body: bytes) -> tuple[ThreadingHTTPServer, threading.Thread]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _NodeHandler)
    server.response_body = body
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    return server, thread


def _request(server: ThreadingHTTPServer) -> str:
    host, port = server.server_address
    with urllib.request.urlopen(f"http://{host}:{port}/health", timeout=1.0) as response:
        return response.read().decode("ascii")


def _failover(secondary_available: bool, rto_ms: float) -> dict:
    primary, primary_thread = _start_node(b"PRIMARY")
    secondary = None
    secondary_thread = None
    primary_response = _request(primary)
    start = time.perf_counter()
    primary.shutdown()
    primary.server_close()
    primary_thread.join(timeout=1.0)
    secondary_response = None
    if secondary_available:
        secondary, secondary_thread = _start_node(b"SECONDARY")
        secondary_response = _request(secondary)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    if secondary is not None:
        secondary.shutdown()
        secondary.server_close()
        secondary_thread.join(timeout=1.0)
    recovered = secondary_response == "SECONDARY"
    return {
        "primary_initial_response": primary_response,
        "primary_shutdown": True,
        "secondary_available": secondary_available,
        "secondary_response": secondary_response,
        "recovery_ms": elapsed_ms,
        "rto_ms": rto_ms,
        "recovery_success": recovered and elapsed_ms <= rto_ms,
        "service_transferred": recovered,
        "loopback_only": True,
    }


def _sqlite_recovery(root: Path, allowed_loss: int) -> dict:
    primary_path = root / "primary.sqlite"
    replica_path = root / "replica.sqlite"
    primary = sqlite3.connect(primary_path)
    replica = sqlite3.connect(replica_path)
    try:
        primary.execute("CREATE TABLE writes (sequence INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        replica.execute("CREATE TABLE writes (sequence INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        primary.commit()
        replica.commit()
        last_replicated = 0
        for sequence in range(1, 11):
            primary.execute("INSERT INTO writes(sequence, payload) VALUES (?, ?)", (sequence, f"confirmed-{sequence}"))
            primary.commit()
            if sequence % 2 == 0 and sequence < 10:
                primary.backup(replica)
                last_replicated = sequence
        primary.close()
        primary = None
        recovered = replica.execute("SELECT sequence, payload FROM writes ORDER BY sequence").fetchall()
        confirmed = 10
        recovered_count = len(recovered)
        lost = confirmed - recovered_count
        return {
            "confirmed_writes": confirmed,
            "last_replicated_sequence": last_replicated,
            "recovered_writes": recovered_count,
            "lost_writes": lost,
            "allowed_loss": allowed_loss,
            "rpo_met": lost <= allowed_loss,
            "recovered_sequences": [row[0] for row in recovered],
        }
    finally:
        if primary is not None:
            primary.close()
        replica.close()


def d12_recovery_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(case_id, str) or case_id not in {f"MGL5-INF-{number:04d}" for number in range(578, 581)}:
        return {"rejected": True, "reason": "unsupported_source_case"}
    number = int(case_id[-4:])
    if variant not in {"normal", "negative", "boundary"} or not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_binding_mismatch"}

    temp_root: str | None = None
    with tempfile.TemporaryDirectory(prefix=f"c05-d12-recovery-{number:04d}-") as temp_root:
        root = Path(temp_root)
        fixture_path = root / "fixture.json"
        fixture_path.write_bytes(_encode(fixture))
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture

        if number == 578:
            secondary_available = variant != "negative"
            artifact = _failover(secondary_available, 2500.0)
        elif number == 579:
            rto_ms = 0.0 if variant == "negative" else 2500.0
            artifact = _failover(True, rto_ms)
        else:
            allowed_loss = 1 if variant == "negative" else 2
            artifact = _sqlite_recovery(root, allowed_loss)

        payload = _encode(artifact)
        artifact_path = root / "artifact.json"
        artifact_path.write_bytes(payload)
        artifact_verified = json.loads(artifact_path.read_text(encoding="utf-8")) == artifact
        observed = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "artifact": artifact,
            "artifact_bytes": len(payload),
            "artifact_sha256": hashlib.sha256(payload).hexdigest(),
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": fixture_verified,
            "artifact_verified": artifact_verified,
            "external_network_used": False,
            "host_services_mutated": False,
            "worktree_mutated": False,
        }
    observed["fixture_root_removed_on_return"] = bool(temp_root) and not Path(temp_root).exists()
    return observed
