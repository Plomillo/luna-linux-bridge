"""Independent address oracle for INF-0251..0256. Uses ipaddress, not the executor."""
from __future__ import annotations

import ipaddress


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        isinstance(observed, dict)
        and observed.get("case_id") == arguments.get("case_id")
        and observed.get("variant") == arguments.get("variant")
        and observed.get("network_used") is False
    )


def _ipv4(text: object) -> ipaddress.IPv4Address | None:
    try:
        return ipaddress.IPv4Address(text) if isinstance(text, str) else None
    except ipaddress.AddressValueError:
        return None


def ip_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture") if isinstance(arguments.get("fixture"), dict) else {}
    ok = False
    if not _identity(arguments, observed):
        return {"ok": False, "method": "independent address identity and no network use"}
    if case_id == "MGL5-INF-0251" and variant == "negative":
        ok = (
            _ipv4(fixture.get("address")) is None
            and observed.get("rejected") is True
            and observed.get("reason") == "octet_out_of_range"
            and observed.get("accepted") is False
        )
    elif case_id == "MGL5-INF-0251":
        first = _ipv4(fixture.get("first"))
        second = _ipv4(fixture.get("second"))
        ok = (
            first is not None
            and second is None
            and observed.get("first_accepted") is True
            and observed.get("second_accepted") is False
            and observed.get("second_reason") == "octet_out_of_range"
            and observed.get("rejected") is False
        ) if variant == "normal" else (
            first == ipaddress.IPv4Address("192.0.2.0")
            and second == ipaddress.IPv4Address("192.0.2.255")
            and observed.get("first_accepted") is True
            and observed.get("second_accepted") is True
            and observed.get("rejected") is False
        )
    elif case_id == "MGL5-INF-0252":
        try:
            left = ipaddress.IPv6Address(fixture.get("compressed"))
            right = ipaddress.IPv6Address(fixture.get("expanded"))
            same = left.packed == right.packed
        except ipaddress.AddressValueError:
            same = False
        ok = observed.get("same_binary") is same and observed.get("rejected") is False
        if variant == "negative":
            ok = ok and same is False
        if variant == "boundary":
            ok = ok and same is True and observed.get("case_folded") is True
    elif case_id == "MGL5-INF-0253":
        address = fixture.get("address")
        if variant == "normal":
            ok = (
                isinstance(address, str)
                and address.count("::") > 1
                and observed.get("rejected") is True
                and observed.get("reason") == "double_compression"
                and observed.get("accepted") is False
            )
        else:
            try:
                parsed = ipaddress.IPv6Address(address)
            except ipaddress.AddressValueError:
                parsed = None
            ok = (
                parsed is not None
                and observed.get("rejected") is False
                and observed.get("accepted") is True
                and observed.get("unspecified") is (parsed.packed == bytes(16))
            )
    elif case_id == "MGL5-INF-0254":
        try:
            network = ipaddress.ip_interface(fixture.get("cidr")).network
        except (TypeError, ValueError):
            network = None
        if variant == "negative":
            ok = network is None and observed.get("rejected") is True and observed.get("reason") == "prefix_out_of_range"
        elif network is not None:
            ok = (
                observed.get("rejected") is False
                and observed.get("network") == str(network.network_address)
                and observed.get("broadcast") == str(network.broadcast_address)
                and observed.get("prefix_length") == network.prefixlen
            )
    elif case_id == "MGL5-INF-0255":
        try:
            network = ipaddress.IPv6Network(fixture.get("cidr"), strict=False)
        except (TypeError, ValueError):
            network = None
        if variant == "negative":
            ok = network is None and observed.get("rejected") is True and observed.get("reason") == "prefix_out_of_range"
        elif network is not None:
            ok = observed.get("rejected") is False and observed.get("prefix") == str(network) and observed.get("prefix_length") == network.prefixlen
    elif case_id == "MGL5-INF-0256":
        try:
            network = ipaddress.IPv4Network(f"0.0.0.0/{fixture.get('mask')}")
        except (TypeError, ValueError):
            network = None
        if variant == "normal":
            ok = network is None and observed.get("rejected") is True and observed.get("reason") == "non_contiguous_mask"
        elif network is not None:
            ok = (
                observed.get("rejected") is False
                and observed.get("prefix_length") == network.prefixlen
                and observed.get("mask") == fixture.get("mask")
            )
    return {"ok": bool(ok), "method": "independent ipaddress reference for address, prefix, and mask"}
