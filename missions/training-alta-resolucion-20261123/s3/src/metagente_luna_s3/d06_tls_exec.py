"""Loopback-only TLS certificate and protocol probes for D06 cases INF-0281..0285."""
from __future__ import annotations

import hashlib
import socket
import ssl
import tempfile
import threading
from pathlib import Path

from metagente_luna_s3.d06_tls_fixtures import fixture_material

_VERSION = {
    "TLS1.2": ssl.TLSVersion.TLSv1_2,
    "TLS1.3": ssl.TLSVersion.TLSv1_3,
}


def _classify(exc: BaseException) -> str | None:
    if isinstance(exc, ssl.SSLCertVerificationError):
        if exc.verify_code == 10:
            return "CERT_EXPIRED"
        if exc.verify_code == 62:
            return "HOSTNAME_MISMATCH"
        if exc.verify_code in {18, 19, 20, 21, 27, 28}:
            return "UNTRUSTED_CA"
    message = str(exc).lower()
    if any(token in message for token in (
        "protocol version", "unsupported protocol", "no protocols available",
        "version too low", "wrong version number",
    )):
        return "TLS_VERSION_MISMATCH"
    return None


def tls_probe(
    fixture_id: str,
    hostname: str,
    client_min_version: str,
    client_max_version: str,
    server_min_version: str,
    server_max_version: str,
) -> dict:
    if fixture_id not in {"valid", "expired", "wrong_host", "wildcard", "untrusted"}:
        return {"rejected": True, "reason": "unknown_tls_fixture"}
    versions = (client_min_version, client_max_version, server_min_version, server_max_version)
    if any(version not in _VERSION for version in versions):
        return {"rejected": True, "reason": "unsupported_tls_version"}
    if _VERSION[client_min_version] > _VERSION[client_max_version]:
        return {"rejected": True, "reason": "invalid_client_version_range"}
    if _VERSION[server_min_version] > _VERSION[server_max_version]:
        return {"rejected": True, "reason": "invalid_server_version_range"}
    certificate_pem, ca_pem, key_pem = fixture_material(fixture_id)

    with tempfile.TemporaryDirectory(prefix="c05-tls-") as temporary:
        root = Path(temporary)
        cert_path = root / "server.pem"
        key_path = root / "server.key"
        ca_path = root / "trusted-root.pem"
        cert_path.write_text(certificate_pem, encoding="ascii")
        key_path.write_text(key_pem, encoding="ascii")
        ca_path.write_text(ca_pem, encoding="ascii")

        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.minimum_version = _VERSION[server_min_version]
        server_context.maximum_version = _VERSION[server_max_version]
        server_context.load_cert_chain(str(cert_path), str(key_path))

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.settimeout(2.0)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        server_state: dict = {}

        def serve() -> None:
            try:
                raw_connection, _ = listener.accept()
                raw_connection.settimeout(2.0)
                with server_context.wrap_socket(raw_connection, server_side=True) as connection:
                    server_state["version"] = connection.version()
                    cipher = connection.cipher()
                    server_state["cipher"] = cipher[0] if cipher else None
                    request = connection.recv(4)
                    server_state["request_response_ok"] = request == b"ping"
                    if request == b"ping":
                        connection.sendall(b"pong")
            except (OSError, ssl.SSLError) as exc:
                server_state["failure_class"] = _classify(exc) or "TLS_HANDSHAKE_FAILED"
            finally:
                listener.close()

        server_thread = threading.Thread(target=serve, name="c05-tls-loopback", daemon=True)
        server_thread.start()

        client_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        client_context.minimum_version = _VERSION[client_min_version]
        client_context.maximum_version = _VERSION[client_max_version]
        client_context.check_hostname = True
        client_context.verify_mode = ssl.CERT_REQUIRED
        client_context.load_verify_locations(cafile=str(ca_path))

        connected = False
        failure_class = None
        verification_code = None
        negotiated_version = None
        cipher_name = None
        peer_certificate_sha256 = None
        request_response_ok = False
        try:
            raw_client = socket.create_connection(("127.0.0.1", port), timeout=2.0)
            raw_client.settimeout(2.0)
            with client_context.wrap_socket(raw_client, server_hostname=hostname) as connection:
                negotiated_version = connection.version()
                cipher = connection.cipher()
                cipher_name = cipher[0] if cipher else None
                peer_certificate = connection.getpeercert(binary_form=True)
                peer_certificate_sha256 = hashlib.sha256(peer_certificate).hexdigest()
                connection.sendall(b"ping")
                request_response_ok = connection.recv(4) == b"pong"
                connected = request_response_ok
        except (OSError, ssl.SSLError) as exc:
            failure_class = _classify(exc) or "TLS_HANDSHAKE_FAILED"
            verification_code = getattr(exc, "verify_code", None)
        finally:
            server_thread.join(timeout=2.5)

        if failure_class is None and not connected:
            failure_class = server_state.get("failure_class") or "TLS_HANDSHAKE_FAILED"
        return {
            "rejected": False,
            "fixture_id": fixture_id,
            "hostname": hostname,
            "connected": connected,
            "failure_class": failure_class,
            "verification_code": verification_code,
            "negotiated_version": negotiated_version,
            "server_version": server_state.get("version"),
            "cipher": cipher_name or server_state.get("cipher"),
            "peer_certificate_sha256": peer_certificate_sha256,
            "request_response_ok": request_response_ok,
            "loopback_only": True,
            "external_network_used": False,
        }
