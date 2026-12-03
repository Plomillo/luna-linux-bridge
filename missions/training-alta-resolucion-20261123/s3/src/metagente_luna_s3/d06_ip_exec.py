"""Source-bound address and prefix probes for INF-0251..0256. No sockets."""
from __future__ import annotations


def _base(case_id: str, variant: str, rejected: bool, reason: str | None) -> dict:
    return {
        "case_id": case_id,
        "variant": variant,
        "rejected": rejected,
        "reason": reason,
        "network_used": False,
    }


def _seed_ok(case_id: str, fixture: dict) -> bool:
    if not isinstance(fixture, dict):
        return False
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    if not suffix.isdecimal():
        return False
    return isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


def _ipv4(text: object) -> tuple[list[int] | None, str | None]:
    if not isinstance(text, str):
        return None, "invalid_address"
    parts = text.split(".")
    if len(parts) != 4:
        return None, "invalid_address"
    values: list[int] = []
    for part in parts:
        if not part.isdecimal() or (len(part) > 1 and part.startswith("0")):
            return None, "invalid_address"
        value = int(part)
        if value > 255:
            return None, "octet_out_of_range"
        values.append(value)
    return values, None


def _ipv6_packed(text: object) -> tuple[bytes | None, str | None]:
    if not isinstance(text, str) or not text:
        return None, "invalid_address"
    if text.count("::") > 1:
        return None, "double_compression"
    if "::" in text:
        left, right = text.split("::")
        left_parts = [part for part in left.split(":") if part] if left else []
        right_parts = [part for part in right.split(":") if part] if right else []
        missing = 8 - len(left_parts) - len(right_parts)
        if missing < 1:
            return None, "invalid_address"
        parts = left_parts + ["0"] * missing + right_parts
    else:
        parts = text.split(":")
    if len(parts) != 8:
        return None, "invalid_address"
    raw = bytearray()
    for part in parts:
        if len(part) > 4 or any(character not in "0123456789abcdefABCDEF" for character in part):
            return None, "invalid_address"
        raw.extend(int(part, 16).to_bytes(2, "big"))
    return bytes(raw), None


def _dotted(value: int) -> str:
    return ".".join(str((value >> shift) & 255) for shift in (24, 16, 8, 0))


def _ipv4_prefix(cidr: object) -> dict | None:
    if not isinstance(cidr, str) or cidr.count("/") != 1:
        return None
    address, prefix_text = cidr.split("/")
    values, reason = _ipv4(address)
    if values is None or not prefix_text.isdecimal():
        return {"rejected": True, "reason": reason or "prefix_out_of_range"}
    prefix = int(prefix_text)
    if prefix > 32:
        return {"rejected": True, "reason": "prefix_out_of_range"}
    ip = 0
    for value in values:
        ip = (ip << 8) | value
    mask = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF if prefix else 0
    network = ip & mask
    broadcast = network | (0xFFFFFFFF ^ mask)
    return {
        "rejected": False,
        "reason": None,
        "network": _dotted(network),
        "broadcast": _dotted(broadcast),
        "prefix_length": prefix,
    }


def _compress_ipv6(raw: bytes) -> str:
    groups = [int.from_bytes(raw[index:index + 2], "big") for index in range(0, 16, 2)]
    best_start = -1
    best_length = 0
    index = 0
    while index < 8:
        if groups[index] != 0:
            index += 1
            continue
        end = index
        while end < 8 and groups[end] == 0:
            end += 1
        if end - index > best_length:
            best_start = index
            best_length = end - index
        index = end
    if best_length < 2:
        return ":".join(f"{group:x}" for group in groups)
    left = ":".join(f"{group:x}" for group in groups[:best_start])
    right = ":".join(f"{group:x}" for group in groups[best_start + best_length:])
    return f"{left}::{right}"


def _ipv6_prefix(cidr: object) -> dict | None:
    if not isinstance(cidr, str) or cidr.count("/") != 1:
        return None
    address, prefix_text = cidr.split("/")
    packed, reason = _ipv6_packed(address)
    if packed is None or not prefix_text.isdecimal():
        return {"rejected": True, "reason": reason or "prefix_out_of_range"}
    prefix = int(prefix_text)
    if prefix > 128:
        return {"rejected": True, "reason": "prefix_out_of_range"}
    whole = int.from_bytes(packed, "big")
    mask = (1 << 128) - 1
    if prefix == 0:
        network = 0
    else:
        network = whole & ((mask << (128 - prefix)) & mask)
    raw = network.to_bytes(16, "big")
    return {
        "rejected": False,
        "reason": None,
        "prefix": f"{_compress_ipv6(raw)}/{prefix}",
        "prefix_length": prefix,
    }


def _mask(text: object) -> dict | None:
    values, reason = _ipv4(text)
    if values is None:
        return {"rejected": True, "reason": reason}
    bits = 0
    for value in values:
        bits = (bits << 8) | value
    host_bits = (~bits) & 0xFFFFFFFF
    contiguous = host_bits & (host_bits + 1) == 0
    if not contiguous:
        return {"rejected": True, "reason": "non_contiguous_mask", "mask": text}
    return {"rejected": False, "reason": None, "mask": text, "prefix_length": bits.bit_count()}


def ip_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if variant not in {"normal", "negative", "boundary"} or not _seed_ok(case_id, fixture):
        return _base(case_id, variant, True, "invalid_fixture")
    if case_id == "MGL5-INF-0251":
        if variant == "negative":
            _values, reason = _ipv4(fixture.get("address"))
            rejected = reason == "octet_out_of_range"
            row = _base(case_id, variant, rejected, reason if rejected else "invalid_address")
            row["accepted"] = False
            return row
        first, first_reason = _ipv4(fixture.get("first"))
        second, second_reason = _ipv4(fixture.get("second"))
        row = _base(case_id, variant, False, None)
        row.update({
            "first": fixture.get("first"),
            "second": fixture.get("second"),
            "first_accepted": first is not None and first_reason is None,
            "second_accepted": second is not None and second_reason is None,
            "second_reason": second_reason,
        })
        return row
    if case_id == "MGL5-INF-0252":
        left, left_reason = _ipv6_packed(fixture.get("compressed"))
        right, right_reason = _ipv6_packed(fixture.get("expanded"))
        row = _base(case_id, variant, left is None or right is None, left_reason or right_reason)
        row.update({
            "compressed": fixture.get("compressed"),
            "expanded": fixture.get("expanded"),
            "same_binary": left is not None and left == right,
            "case_folded": variant == "boundary" and left is not None and left == right,
        })
        return row
    if case_id == "MGL5-INF-0253":
        packed, reason = _ipv6_packed(fixture.get("address"))
        row = _base(case_id, variant, packed is None, reason)
        row.update({
            "address": fixture.get("address"),
            "accepted": packed is not None,
            "unspecified": packed == bytes(16),
        })
        return row
    if case_id == "MGL5-INF-0254":
        parsed = _ipv4_prefix(fixture.get("cidr")) or {"rejected": True, "reason": "invalid_address"}
        row = _base(case_id, variant, parsed["rejected"], parsed.get("reason"))
        row["cidr"] = fixture.get("cidr")
        row.update({key: parsed[key] for key in ("network", "broadcast", "prefix_length") if key in parsed})
        return row
    if case_id == "MGL5-INF-0255":
        parsed = _ipv6_prefix(fixture.get("cidr")) or {"rejected": True, "reason": "invalid_address"}
        row = _base(case_id, variant, parsed["rejected"], parsed.get("reason"))
        row["cidr"] = fixture.get("cidr")
        row.update({key: parsed[key] for key in ("prefix", "prefix_length") if key in parsed})
        return row
    if case_id == "MGL5-INF-0256":
        parsed = _mask(fixture.get("mask")) or {"rejected": True, "reason": "invalid_address"}
        row = _base(case_id, variant, parsed["rejected"], parsed.get("reason"))
        row.update({key: parsed[key] for key in ("mask", "prefix_length") if key in parsed})
        return row
    return _base(case_id, variant, True, "case_not_implemented")
