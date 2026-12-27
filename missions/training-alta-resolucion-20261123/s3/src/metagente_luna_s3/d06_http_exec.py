"""Loopback HTTP protocol probes for INF-0272..0277 and INF-0278..0280."""
from __future__ import annotations

import gzip
import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


def http_probe(case_id: str, variant: str, fixture: dict) -> dict:
    allowed = {
        "MGL5-INF-0272", "MGL5-INF-0273", "MGL5-INF-0274",
        "MGL5-INF-0275", "MGL5-INF-0276", "MGL5-INF-0277", "MGL5-INF-0278", "MGL5-INF-0279",
        "MGL5-INF-0280",
    }
    if case_id not in allowed or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_http_fixture"}
    state = {"resources": [], "value": None, "version": 0, "writes": 0}
    range_fixture = bytes(range(256)) * 2
    gzip_reference = json.dumps(
        {"case_id": case_id, "payload": "compressed"},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, _format, *args):
            return

        def _send(self, status: int, body: bytes, headers: dict[str, str] | None = None):
            self.send_response(status)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            if body:
                self.wfile.write(body)
            self.close_connection = True

        def do_GET(self):
            if case_id == "MGL5-INF-0277":
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Trailer", "X-Fixture-Checksum")
                self.send_header("Connection", "close")
                self.end_headers()
                chunks = {"normal": (b"Wiki", b"pedia", b" in chunks."), "negative": (b"Wiki", b"pedia", b" corrupted."), "boundary": (b"a", b"b", b"c")}[variant]
                for chunk in chunks:
                    self.wfile.write(format(len(chunk), "X").encode("ascii") + bytes([13, 10]))
                    self.wfile.write(chunk + bytes([13, 10]))
                self.wfile.write(b"0" + bytes([13, 10]) + b"X-Fixture-Checksum: fixture-sha256" + bytes([13, 10, 13, 10]))
                self.wfile.flush()
                self.close_connection = True
                return
            if case_id == "MGL5-INF-0272":
                if variant == "negative":
                    self._send(200, b'{"case_id":"wrong"}', {"Content-Type": "text/plain"})
                elif variant == "boundary":
                    self._send(200, b'{ "case_id": "MGL5-INF-0272", "status": "ok" }', {"Content-Type": "application/json"})
                else:
                    self._send(200, b'{"case_id":"MGL5-INF-0272","status":"ok"}', {"Content-Type": "application/json"})
                return
            if case_id == "MGL5-INF-0275":
                routes = {
                    "normal": {"/start": (302, "/middle"), "/middle": (301, "/final")},
                    "negative": {"/start": (302, "/middle"), "/middle": (302, "/start")},
                    "boundary": {"/start": (302, "/final")},
                }[variant]
                if self.path in routes:
                    status, location = routes[self.path]
                    self._send(status, b"", {"Location": location})
                else:
                    self._send(200, b"destination", {"Content-Type": "text/plain"})
                return
            if case_id == "MGL5-INF-0278":
                body = gzip.compress(b"" if variant == "boundary" else (b"not-a-gzip-stream" if variant == "negative" else gzip_reference), mtime=0)
                self._send(200, body, {"Content-Type": "application/json", "Content-Encoding": "gzip"})
                return
            if case_id == "MGL5-INF-0279":
                etag = '"v1"'
                supplied = self.headers.get("If-None-Match")
                matches = supplied in {etag, 'W/"v1"', "*"}
                if matches:
                    self._send(304, b"", {"ETag": etag})
                else:
                    self._send(200, b'{"version":1}', {"ETag": etag, "Content-Type": "application/json"})
                return
            if case_id == "MGL5-INF-0280":
                range_value = self.headers.get("Range", "")
                requested = {
                    "normal": "bytes=100-199",
                    "negative": "bytes=100-200",
                    "boundary": "bytes=511-511",
                }[variant]
                if range_value != requested:
                    self._send(416, b"", {"Content-Range": f"bytes */{len(range_fixture)}"})
                    return
                start, end = (int(x) for x in requested.removeprefix("bytes=").split("-"))
                body = range_fixture[start:end + 1]
                self._send(206, body, {
                    "Content-Range": f"bytes {start}-{end}/{len(range_fixture)}",
                    "Accept-Ranges": "bytes",
                    "Content-Type": "application/octet-stream",
                })
                return
            self._send(404, b"")

        def do_POST(self):
            if case_id == "MGL5-INF-0276":
                declared = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(declared)
                if len(raw) != declared:
                    self._send(400, b"length-mismatch-rejected", {"Content-Type": "text/plain"})
                else:
                    self._send(200, b"length-valid", {"Content-Type": "text/plain"})
                return
            if case_id != "MGL5-INF-0273":
                self._send(405, b"")
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, b'{"error":"invalid_json"}', {"Content-Type": "application/json"})
                return
            resource_id = f"res-MGL5-INF-0273-{len(state['resources']) + 1}"
            state["resources"].append({"id": resource_id, "payload": payload})
            body = json.dumps({"id": resource_id}, sort_keys=True).encode()
            self._send(201, body, {"Content-Type": "application/json", "Location": f"/resources/{resource_id}"})

        def do_PUT(self):
            if case_id != "MGL5-INF-0274":
                self._send(405, b"")
                return
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if variant == "negative" or payload != state["value"]:
                state["version"] += 1
            state["value"] = payload
            state["writes"] += 1
            self._send(204, b"")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    host, port = server.server_address
    started = time.monotonic()
    observed: dict = {
        "rejected": False,
        "case_id": case_id,
        "variant": variant,
        "loopback_only": True,
        "external_network_used": False,
    }

    def request(method: str, path: str, body: bytes | None = None, headers: dict | None = None):
        connection = http.client.HTTPConnection(host, port, timeout=float(fixture.get("timeout_seconds", 2)))
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read()
        result = (response.status, {k.lower(): v for k, v in response.getheaders()}, data)
        connection.close()
        return result

    try:
        if case_id == "MGL5-INF-0276":
            import socket
            declared, payload = {"normal": (5, b"abc"), "negative": (2, b"abc"), "boundary": (0, b"")}[variant]
            raw_request = b"POST /length HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: " + str(declared).encode() + b"\r\nConnection: close\r\n\r\n" + payload
            client = socket.create_connection((host, port), timeout=float(fixture.get("timeout_seconds", 2)))
            client.sendall(raw_request)
            client.shutdown(socket.SHUT_WR)
            response_data = bytearray()
            while True:
                chunk = client.recv(4096)
                if not chunk:
                    break
                response_data.extend(chunk)
            client.close()
            response_head, _, response_body = bytes(response_data).partition(b"\r\n\r\n")
            status_line = response_head.split(b"\r\n", 1)[0].decode("ascii", "replace")
            status = int(status_line.split()[1]) if len(status_line.split()) > 1 else 0
            observed.update({"status": status, "declared_length": declared, "actual_length": len(payload), "length_mismatch": declared != len(payload), "body_hex": response_body.hex(), "raw_request_hex": raw_request.hex()})
        elif case_id == "MGL5-INF-0277":
            import socket
            raw_request = b"GET /chunked HTTP/1.1" + bytes([13, 10]) + b"Host: 127.0.0.1" + bytes([13, 10]) + b"Connection: close" + bytes([13, 10, 13, 10])
            client = socket.create_connection((host, port), timeout=float(fixture.get("timeout_seconds", 2)))
            client.sendall(raw_request)
            response_data = bytearray()
            while True:
                part = client.recv(4096)
                if not part:
                    break
                response_data.extend(part)
            client.close()
            response_head, separator, wire_body = bytes(response_data).partition(bytes([13, 10, 13, 10]))
            status_line = response_head.split(bytes([13, 10]), 1)[0].decode("ascii", "replace")
            status_parts = status_line.split()
            status = int(status_parts[1]) if len(status_parts) > 1 else 0
            headers = {}
            for header_line in response_head.split(bytes([13, 10]))[1:]:
                name, colon, value = header_line.partition(b":")
                if colon:
                    headers[name.decode("ascii", "replace").lower()] = value.strip().decode("ascii", "replace")
            cursor = 0
            decoded = bytearray()
            chunk_sizes = []
            trailers = {}
            framing_valid = bool(separator)
            while framing_valid:
                line_end = wire_body.find(bytes([13, 10]), cursor)
                if line_end < 0:
                    framing_valid = False
                    break
                size_token = wire_body[cursor:line_end].split(b";", 1)[0]
                try:
                    chunk_size = int(size_token, 16)
                except ValueError:
                    framing_valid = False
                    break
                cursor = line_end + 2
                if chunk_size == 0:
                    while True:
                        trailer_end = wire_body.find(bytes([13, 10]), cursor)
                        if trailer_end < 0:
                            framing_valid = False
                            break
                        trailer_line = wire_body[cursor:trailer_end]
                        cursor = trailer_end + 2
                        if not trailer_line:
                            break
                        name, colon, value = trailer_line.partition(b":")
                        if not colon:
                            framing_valid = False
                            break
                        trailers[name.decode("ascii", "replace").lower()] = value.strip().decode("ascii", "replace")
                    break
                chunk_end = cursor + chunk_size
                if chunk_end + 2 > len(wire_body) or wire_body[chunk_end:chunk_end + 2] != bytes([13, 10]):
                    framing_valid = False
                    break
                chunk_sizes.append(chunk_size)
                decoded.extend(wire_body[cursor:chunk_end])
                cursor = chunk_end + 2
            framing_valid = framing_valid and cursor == len(wire_body)
            observed.update({
                "status": status, "headers": headers, "body_hex": bytes(decoded).hex(),
                "decoded": bytes(decoded).decode("utf-8", "replace"),
                "chunked_header": headers.get("transfer-encoding") == "chunked",
                "three_chunks_fixture": len(chunk_sizes) == 3, "chunk_sizes": chunk_sizes,
                "trailer_fixture": "X-Fixture-Checksum", "trailers": trailers,
                "framing_valid": framing_valid, "raw_response_hex": bytes(response_data).hex(),
            })
        elif case_id == "MGL5-INF-0272":
            status, headers, body = request("GET", "/json")
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError:
                parsed = None
            contract_ok = status == 200 and headers.get("content-type") == "application/json" and parsed == {"case_id": case_id, "status": "ok"}
            observed.update({"status": status, "headers": headers, "body_hex": body.hex(), "parsed_json": parsed, "contract_ok": contract_ok})
        elif case_id == "MGL5-INF-0273":
            payload = b"{" if variant == "negative" else (b'{"name":""}' if variant == "boundary" else json.dumps({"name": case_id}).encode())
            status, headers, body = request("POST", "/resources", payload, {"Content-Type": "application/json"})
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError:
                parsed = None
            observed.update({
                "status": status, "headers": headers, "body_hex": body.hex(),
                "parsed_json": parsed, "resource_count": len(state["resources"]),
                "resources": state["resources"],
            })
        elif case_id == "MGL5-INF-0274":
            payload = b'{"value":"same"}' if variant != "boundary" else b'{"value":""}'
            status1, headers1, _ = request("PUT", "/resource/1", payload, {"Content-Type": "application/json"})
            status2, headers2, _ = request("PUT", "/resource/1", payload, {"Content-Type": "application/json"})
            observed.update({
                "statuses": [status1, status2], "headers": [headers1, headers2],
                "final_value": state["value"], "version": state["version"], "write_requests": state["writes"],
            })
        elif case_id == "MGL5-INF-0275":
            current = "/start"
            visited = set()
            hops = 0
            cycle = False
            final_status = None
            final_body = b""
            chain = []
            while hops <= 3:
                if current in visited:
                    cycle = True
                    break
                visited.add(current)
                status, headers, body = request("GET", current)
                chain.append({"path": current, "status": status, "location": headers.get("location")})
                if status not in {301, 302, 303, 307, 308}:
                    final_status, final_body = status, body
                    break
                location = headers.get("location")
                if not location or location in visited or hops == 3:
                    cycle = True
                    break
                current = urlsplit(location).path
                hops += 1
            observed.update({"redirect_chain": chain, "redirect_hops": hops, "cycle_detected": cycle, "final_status": final_status, "final_body_hex": final_body.hex()})
        elif case_id == "MGL5-INF-0278":
            status, headers, body = request("GET", "/gzip", headers={"Accept-Encoding": "gzip"})
            try:
                decompressed = gzip.decompress(body)
                decompress_ok = True
            except (OSError, EOFError):
                decompressed = b""
                decompress_ok = False
            observed.update({
                "status": status, "headers": headers, "body_hex": body.hex(),
                "decompressed_hex": decompressed.hex(), "decompress_ok": decompress_ok, "accept_encoding_sent": True,
                "reference_hex": (b"" if variant == "boundary" else gzip_reference).hex(),
            })
        elif case_id == "MGL5-INF-0279":
            first_status, first_headers, first_body = request("GET", "/cache")
            etag = first_headers.get("etag", "")
            validator = {"normal": etag, "negative": '"wrong"', "boundary": 'W/"v1"'}[variant]
            second_status, second_headers, second_body = request("GET", "/cache", headers={"If-None-Match": validator})
            reused = second_status == 304 and second_body == b"" and first_body != b""
            representation = first_body if second_status == 304 else second_body
            observed.update({
                "first_status": first_status, "first_body_hex": first_body.hex(),
                "etag": etag, "validator_sent": validator,
                "second_status": second_status, "second_headers": second_headers,
                "second_body_hex": second_body.hex(), "reused_body_hex": representation.hex(), "cached_body_reused": reused,
            })
        elif case_id == "MGL5-INF-0280":
            range_header = {"normal": "bytes=100-199", "negative": "bytes=100-200", "boundary": "bytes=511-511"}[variant]
            status, headers, body = request("GET", "/range", headers={"Range": range_header})
            start, end = (int(x) for x in range_header.removeprefix("bytes=").split("-"))
            observed.update({
                "status": status, "headers": headers, "body_hex": body.hex(),
                "range_header": range_header, "expected_body_hex": range_fixture[start:end + 1].hex(),
                "body_length": len(body), "fixture_length": len(range_fixture),
            })
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=1)
    observed["elapsed_ms"] = round((time.monotonic() - started) * 1000, 3)
    return observed
