"""Independent DNS wire oracle for INF-0257..0262; no executor imports."""
from __future__ import annotations

import ipaddress
import struct


def _name(packet: bytes, offset: int) -> tuple[str, int]:
    labels = []
    cursor = offset
    end = None
    seen = set()
    while cursor < len(packet):
        if cursor in seen:
            raise ValueError("DNS compression pointer cycle")
        seen.add(cursor)
        size = packet[cursor]
        if size & 0xC0 == 0xC0:
            if cursor + 1 >= len(packet):
                raise ValueError("truncated DNS compression pointer")
            pointer = ((size & 0x3F) << 8) | packet[cursor + 1]
            if end is None:
                end = cursor + 2
            cursor = pointer
            continue
        cursor += 1
        if size == 0:
            break
        if cursor + size > len(packet):
            raise ValueError("truncated DNS label")
        labels.append(packet[cursor:cursor + size].decode("ascii").lower())
        cursor += size
    return ".".join(labels), end if end is not None else cursor


def _wire(response_hex: str) -> dict:
    packet = bytes.fromhex(response_hex)
    if len(packet) < 12:
        raise ValueError("short DNS response")
    ident, flags, qd, an, _, _ = struct.unpack_from("!HHHHHH", packet, 0)
    offset = 12
    for _ in range(qd):
        _, offset = _name(packet, offset)
        offset += 4
    answers = []
    for _ in range(an):
        owner, offset = _name(packet, offset)
        rtype, rclass, ttl, length = struct.unpack_from("!HHIH", packet, offset)
        offset += 10
        raw = packet[offset:offset + length]
        if len(raw) != length:
            raise ValueError("truncated DNS RDATA")
        if rtype == 1 and length == 4:
            value = str(ipaddress.IPv4Address(raw))
        elif rtype == 28 and length == 16:
            value = str(ipaddress.IPv6Address(raw))
        elif rtype == 5:
            value, _ = _name(packet, offset)
        else:
            value = raw.hex()
        answers.append({"owner": owner, "type": rtype, "class": rclass, "ttl": ttl, "value": value})
        offset += length
    return {"id": ident, "rcode": flags & 0xF, "answers": answers}


def dns_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    if observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "case/variant identity binding"}
    if observed.get("loopback_only") is not True or observed.get("external_network_used") is not False:
        return {"ok": False, "method": "network isolation assertion"}
    try:
        wire = _wire(observed["response_hex"]) if observed.get("response_hex") else None
    except (ValueError, KeyError, struct.error):
        return {"ok": False, "method": "independent DNS wire decoding"}
    answers = wire["answers"] if wire else []
    rcode = wire["rcode"] if wire else None
    ok = False
    if case_id == "MGL5-INF-0257":
        if variant == "normal":
            ok = rcode == 0 and len(answers) == 1 and answers[0]["type"] == 1 and answers[0]["value"] == "192.0.2.17"
        elif variant == "negative":
            ok = rcode == 3 and not answers
        else:
            ok = rcode == 0 and len(answers) == 1 and answers[0]["value"] == "0.0.0.0"
    elif case_id == "MGL5-INF-0258":
        if variant == "normal":
            ok = rcode == 0 and len(answers) == 1 and answers[0]["type"] == 28 and ipaddress.IPv6Address(answers[0]["value"]) == ipaddress.IPv6Address("2001:db8::1")
        elif variant == "negative":
            ok = rcode == 0 and not answers
        else:
            ok = rcode == 0 and len(answers) == 1 and ipaddress.IPv6Address(answers[0]["value"]) == ipaddress.IPv6Address("::")
    elif case_id == "MGL5-INF-0259":
        cnames = [row["value"] for row in answers if row["type"] == 5]
        visited = {observed.get("query_name")}
        cycle = False
        for target in cnames:
            if target in visited:
                cycle = True
                break
            visited.add(target)
        if variant == "normal":
            ok = rcode == 0 and cnames == ["two.lab.test", "target.lab.test"] and any(row["type"] == 1 and row["value"] == "192.0.2.19" for row in answers) and not cycle
        elif variant == "negative":
            ok = rcode == 0 and cycle is True
        else:
            ok = rcode == 0 and cnames == ["target.lab.test"] and any(row["type"] == 1 for row in answers) and not cycle
    elif case_id == "MGL5-INF-0260":
        if variant == "normal":
            ok = observed.get("timed_out") is False and rcode == 3 and not answers
        elif variant == "negative":
            ok = observed.get("timed_out") is True and wire is None
        else:
            ok = observed.get("timed_out") is False and rcode == 0 and not answers
    elif case_id == "MGL5-INF-0261":
        if variant == "normal":
            ok = observed.get("timed_out") is True and wire is None
        elif variant == "negative":
            ok = observed.get("timed_out") is False and rcode == 3
        else:
            ok = observed.get("timed_out") is False and rcode == 0 and len(answers) == 1 and observed.get("elapsed_ms", 9999) < arguments.get("fixture", {}).get("timeout_seconds", 0.15) * 1000
    elif case_id == "MGL5-INF-0262":
        ttls = [row["ttl"] for row in answers]
        expected = {"normal": 2, "negative": 0, "boundary": 1}[variant]
        ok = rcode == 0 and len(ttls) == 1 and ttls[0] == expected and observed.get("ttls") == ttls
    elif case_id == "MGL5-INF-0263":
        ttl_history = observed.get("ttls", [])
        events = observed.get("cache_events", [])
        query_times = observed.get("query_times", [])
        cache_hits = observed.get("cache_hits")
        requests = observed.get("server_requests")
        last_ttl = answers[0]["ttl"] if len(answers) == 1 else None
        if variant == "normal":
            ok = (
                rcode == 0
                and len(answers) == 1
                and answers[0]["type"] == 1
                and answers[0]["value"] == "192.0.2.23"
                and last_ttl == 1
                and ttl_history == [1, 1, 1]
                and events == ["miss", "hit", "expired_miss"]
                and cache_hits == 1
                and requests == 2
                and len(query_times) == 3
                and query_times[1] - query_times[0] < 1
                and query_times[2] - query_times[0] > 1
            )
        elif variant == "negative":
            ok = (
                rcode == 0 and last_ttl == 1
                and ttl_history == [1, 1, 1]
                and events == ["miss", "miss", "miss"]
                and cache_hits == 0 and requests == 3
            )
        else:
            ok = (
                rcode == 0 and last_ttl == 0
                and ttl_history == [0, 0, 0]
                and events == ["miss", "miss", "miss"]
                and cache_hits == 0 and requests == 3
            )
    return {"ok": bool(ok), "method": "independent DNS packet/header/question/resource-record parser and source criterion"}
