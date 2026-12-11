"""Source-bound address cases INF-0251..0256. The probes send no packets."""
from __future__ import annotations

_PROVENANCE = {
    251: "Source requires accepting 192.0.2.17 and rejecting 192.0.2.256 because an octet is outside 0..255.",
    252: "Source requires 2001:db8::1 and its expanded form to produce the same 16 address bytes.",
    253: "Source requires rejection of an IPv6 literal that contains two :: compressions.",
    254: "Source requires network 192.0.2.128 and broadcast 192.0.2.191 for 192.0.2.130/26.",
    255: "Source requires the /64 prefix 2001:db8:abcd:12::/64 for 2001:db8:abcd:12::5/64.",
    256: "Source requires rejection of the non-contiguous IPv4 mask 255.0.255.0.",
}

_NORMAL = {
    251: {"first": "192.0.2.17", "second": "192.0.2.256"},
    252: {"compressed": "2001:db8::1", "expanded": "2001:0db8:0000:0000:0000:0000:0000:0001"},
    253: {"address": "2001::db8::1"},
    254: {"cidr": "192.0.2.130/26"},
    255: {"cidr": "2001:db8:abcd:12::5/64"},
    256: {"mask": "255.0.255.0"},
}

CASES = [
    {
        "case_id": f"MGL5-INF-{number:04d}",
        "capability_id": "d06_ip_probe",
        "arguments": {
            "case_id": f"MGL5-INF-{number:04d}",
            "variant": "normal",
            "fixture": {"seed": number, **_NORMAL[number]},
        },
        "fixture_provenance": _PROVENANCE[number],
    }
    for number in (251, 252, 253, 254, 255, 256)
]
