"""Loopback-only DNS protocol probes for source cases INF-0257..0262."""
from __future__ import annotations

import ipaddress
import socket
import struct
import threading
import time


def _encode_name(name: str) -> bytes:
    return b"".join(bytes((len(label),)) + label.encode("ascii") for label in name.rstrip(".").split(".")) + b"\0"


def _decode_name(packet: bytes, offset: int) -> tuple[str, int]:
    labels = []
    while offset < len(packet):
        size = packet[offset]
        offset += 1
        if size == 0:
            break
        if size & 0xC0:
            raise ValueError("compressed question name is unsupported")
        if offset + size > len(packet):
            raise ValueError("truncated DNS label")
        labels.append(packet[offset:offset + size].decode("ascii"))
        offset += size
    return ".".join(labels).lower(), offset


def _query(name: str, qtype: int, ident: int) -> bytes:
    return struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0) + _encode_name(name) + struct.pack("!HH", qtype, 1)


def _rr(owner: str, rtype: int, ttl: int, data: bytes) -> bytes:
    return _encode_name(owner) + struct.pack("!HHIH", rtype, 1, ttl, len(data)) + data


def _response(query: bytes, case_id: str, variant: str) -> bytes | None:
    ident = struct.unpack_from("!H", query, 0)[0]
    qname, offset = _decode_name(query, 12)
    question = query[12:offset + 4]
    rcode = 0
    answers: list[bytes] = []
    ttl = 30
    if case_id == "MGL5-INF-0257":
        if variant == "negative":
            rcode = 3
        else:
            address = "0.0.0.0" if variant == "boundary" else "192.0.2.17"
            answers.append(_rr(qname, 1, 30, ipaddress.IPv4Address(address).packed))
    elif case_id == "MGL5-INF-0258":
        if variant == "negative":
            answers = []
        else:
            address = "::" if variant == "boundary" else "2001:db8::1"
            answers.append(_rr(qname, 28, 30, ipaddress.IPv6Address(address).packed))
    elif case_id == "MGL5-INF-0259":
        if variant == "negative":
            answers.extend((
                _rr(qname, 5, 30, _encode_name("two.lab.test")),
                _rr("two.lab.test", 5, 30, _encode_name(qname)),
            ))
        elif variant == "boundary":
            answers.extend((
                _rr(qname, 5, 30, _encode_name("target.lab.test")),
                _rr("target.lab.test", 1, 30, ipaddress.IPv4Address("192.0.2.19").packed),
            ))
        else:
            answers.extend((
                _rr(qname, 5, 30, _encode_name("two.lab.test")),
                _rr("two.lab.test", 5, 30, _encode_name("target.lab.test")),
                _rr("target.lab.test", 1, 30, ipaddress.IPv4Address("192.0.2.19").packed),
            ))
    elif case_id == "MGL5-INF-0260":
        if variant == "negative":
            return None
        rcode = 3 if variant == "normal" else 0
    elif case_id == "MGL5-INF-0261":
        if variant == "normal":
            return None
        if variant == "negative":
            rcode = 3
        else:
            time.sleep(0.02)
            answers.append(_rr(qname, 1, 30, ipaddress.IPv4Address("192.0.2.21").packed))
    elif case_id == "MGL5-INF-0262":
        ttl = 0 if variant == "negative" else (1 if variant == "boundary" else 2)
        answers.append(_rr(qname, 1, ttl, ipaddress.IPv4Address("192.0.2.22").packed))
    elif case_id == "MGL5-INF-0263":
        ttl = 0 if variant == "boundary" else 1
        answers.append(_rr(qname, 1, ttl, ipaddress.IPv4Address("192.0.2.23").packed))
    flags = 0x8180 | rcode
    header = struct.pack("!HHHHHH", ident, flags, 1, len(answers), 0, 0)
    return header + question + b"".join(answers)


def _parse_response(packet: bytes) -> dict:
    if len(packet) < 12:
        raise ValueError("truncated DNS response")
    ident, flags, qd, an, _, _ = struct.unpack_from("!HHHHHH", packet, 0)
    offset = 12
    for _ in range(qd):
        _, offset = _decode_name(packet, offset)
        offset += 4
    answers = []
    for _ in range(an):
        owner, offset = _decode_name(packet, offset)
        if offset + 10 > len(packet):
            raise ValueError("truncated resource record")
        rtype, rclass, ttl, length = struct.unpack_from("!HHIH", packet, offset)
        offset += 10
        rdata_offset = offset
        data = packet[offset:offset + length]
        if len(data) != length:
            raise ValueError("truncated resource data")
        offset += length
        if rtype == 1 and length == 4:
            value = str(ipaddress.IPv4Address(data))
        elif rtype == 28 and length == 16:
            value = str(ipaddress.IPv6Address(data))
        elif rtype == 5:
            value, _ = _decode_name(packet, rdata_offset)
        else:
            value = data.hex()
        answers.append({"owner": owner, "type": rtype, "class": rclass, "ttl": ttl, "value": value})
    return {"id": ident, "rcode": flags & 0xF, "answers": answers}


def dns_probe(case_id: str, variant: str, fixture: dict) -> dict:
    allowed = {f"MGL5-INF-{number:04d}" for number in range(257, 264)}
    if case_id not in allowed or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_dns_fixture"}
    qtype = 28 if case_id == "MGL5-INF-0258" else 1
    qname = {
        "MGL5-INF-0257": "a.lab.test",
        "MGL5-INF-0258": "aaaa.lab.test",
        "MGL5-INF-0259": "alias.lab.test",
        "MGL5-INF-0260": "missing.lab.test",
        "MGL5-INF-0261": "timeout.lab.test",
        "MGL5-INF-0262": "ttl.lab.test",
        "MGL5-INF-0263": "cache.lab.test",
    }[case_id]
    requests = 0
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    server.settimeout(0.05)
    address = server.getsockname()
    stop = threading.Event()

    def serve() -> None:
        nonlocal requests
        while not stop.is_set():
            try:
                packet, peer = server.recvfrom(4096)
            except TimeoutError:
                continue
            except OSError:
                break
            requests += 1
            response = _response(packet, case_id, variant)
            if response is not None:
                try:
                    server.sendto(response, peer)
                except OSError:
                    break

    worker = threading.Thread(target=serve, daemon=True)
    worker.start()
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(float(fixture.get("timeout_seconds", 0.15)))
    ident = 0x257
    started = time.monotonic()
    timed_out = False
    response_hex = ""
    parsed = {"rcode": None, "answers": []}
    ttl_history: list[int] = []
    cache_events: list[str] = []
    query_times: list[float] = []
    cache_hits = 0
    try:
        if case_id == "MGL5-INF-0263":
            cache_entry: tuple[dict, float] | None = None
            for index in range(3):
                now = time.monotonic()
                query_times.append(now)
                if variant == "normal" and cache_entry is not None and now < cache_entry[1]:
                    parsed = cache_entry[0]
                    cache_hits += 1
                    cache_events.append("hit")
                    ttl_history.append(parsed["answers"][0]["ttl"])
                else:
                    if index == 2 and variant == "normal":
                        cache_events.append("expired_miss")
                    else:
                        cache_events.append("miss")
                    client.sendto(_query(qname, qtype, ident + index), address)
                    try:
                        response, _ = client.recvfrom(4096)
                    except TimeoutError:
                        timed_out = True
                        break
                    response_hex = response.hex()
                    parsed = _parse_response(response)
                    response_ttl = parsed["answers"][0]["ttl"] if parsed["answers"] else 0
                    ttl_history.append(response_ttl)
                    if variant == "normal" and response_ttl > 0:
                        cache_entry = (parsed, time.monotonic() + response_ttl)
                if index == 1 and variant == "normal":
                    time.sleep(1.05)
        else:
            client.sendto(_query(qname, qtype, ident), address)
            try:
                response, _ = client.recvfrom(4096)
                response_hex = response.hex()
                parsed = _parse_response(response)
            except TimeoutError:
                timed_out = True
    finally:
        client.close()
        stop.set()
        server.close()
        worker.join(timeout=1)
    elapsed_ms = round((time.monotonic() - started) * 1000, 3)
    values = [row["value"] for row in parsed["answers"]]
    ttl_values = [row["ttl"] for row in parsed["answers"]] if case_id != "MGL5-INF-0263" else ttl_history
    cname_targets = [row["value"] for row in parsed["answers"] if row["type"] == 5]
    cycle_detected = False
    if case_id == "MGL5-INF-0259":
        visited = {qname}
        for target in cname_targets:
            if target in visited:
                cycle_detected = True
                break
            visited.add(target)
    return {
        "rejected": False,
        "case_id": case_id,
        "variant": variant,
        "query_name": qname,
        "query_type": qtype,
        "rcode": parsed["rcode"],
        "answers": parsed["answers"],
        "values": values,
        "ttls": ttl_values,
        "cname_targets": cname_targets,
        "cycle_detected": cycle_detected,
        "timed_out": timed_out,
        "elapsed_ms": elapsed_ms,
        "server_requests": requests,
        "response_hex": response_hex,
        "cache_events": cache_events,
        "cache_hits": cache_hits,
        "query_times": query_times,
        "loopback_only": True,
        "external_network_used": False,
    }
