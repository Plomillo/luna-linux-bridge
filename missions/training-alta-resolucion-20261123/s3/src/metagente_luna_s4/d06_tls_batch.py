"""Source-bound TLS cases INF-0281..0285; loopback only, no external endpoints."""
def _args(
    fixture_id: str,
    hostname: str = "localhost",
    client_min_version: str = "TLS1.2",
    client_max_version: str = "TLS1.3",
    server_min_version: str = "TLS1.2",
    server_max_version: str = "TLS1.3",
) -> dict:
    return {
        "fixture_id": fixture_id,
        "hostname": hostname,
        "client_min_version": client_min_version,
        "client_max_version": client_max_version,
        "server_min_version": server_min_version,
        "server_max_version": server_max_version,
    }


_PROVENANCE = (
    "SOURCE_DERIVED_TLS_LAB: static test-only RSA certificates and private key; "
    "fixed validity windows; fixture bundle SHA-256 "
    "e0e837b26ed83709587b9c800f7cff7fb02aed3dfbfdb82b0c196ede0acc3a0b; "
    "all sockets bind/connect only to 127.0.0.1"
)

CASES = [
    {
        "case_id": "MGL5-INF-0281",
        "capability_id": "d06_tls_probe",
        "arguments": _args("valid"),
        "fixture_provenance": _PROVENANCE,
    },
    {
        "case_id": "MGL5-INF-0282",
        "capability_id": "d06_tls_probe",
        "arguments": _args("expired"),
        "fixture_provenance": _PROVENANCE,
    },
    {
        "case_id": "MGL5-INF-0283",
        "capability_id": "d06_tls_probe",
        "arguments": _args("wrong_host"),
        "fixture_provenance": _PROVENANCE,
    },
    {
        "case_id": "MGL5-INF-0284",
        "capability_id": "d06_tls_probe",
        "arguments": _args("untrusted"),
        "fixture_provenance": _PROVENANCE,
    },
    {
        "case_id": "MGL5-INF-0285",
        "capability_id": "d06_tls_probe",
        "arguments": _args(
            "valid",
            client_min_version="TLS1.2",
            client_max_version="TLS1.3",
            server_min_version="TLS1.2",
            server_max_version="TLS1.2",
        ),
        "fixture_provenance": _PROVENANCE,
    },
]
