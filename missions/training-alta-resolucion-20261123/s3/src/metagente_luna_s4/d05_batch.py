"""Source-bound D05 operating-system executable plans (0201-0209)."""
from __future__ import annotations

CASES = [
    {"case_id":"MGL5-INF-0201","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0201","variant":"normal","fixture":{"os_release_path":"/etc/os-release","seed":201}},"fixture_provenance":"Source requires local kernel/distribution/architecture sources; /etc/os-release and platform.uname are read-only local references."},
    {"case_id":"MGL5-INF-0202","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0202","variant":"normal","fixture":{"exit_code":7,"seed":202}},"fixture_provenance":"Source literal child exit code 7; subprocess is created and reaped by the parent."},
    {"case_id":"MGL5-INF-0203","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0203","variant":"normal","fixture":{"signal":"SIGTERM","seed":203}},"fixture_provenance":"Source specifies SIGTERM; handler runs only in an owned child process."},
    {"case_id":"MGL5-INF-0204","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0204","variant":"normal","fixture":{"signal":"SIGKILL","seed":204}},"fixture_provenance":"Source specifies SIGKILL; signal is sent only to an owned, isolated child process."},
    {"case_id":"MGL5-INF-0205","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0205","variant":"normal","fixture":{"child_exit_code":7,"seed":205}},"fixture_provenance":"Source requires child lifecycle and wait; forked child exits with a controlled status and is always reaped."},
    {"case_id":"MGL5-INF-0206","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0206","variant":"normal","fixture":{"payload_hex":"616263","seed":206}},"fixture_provenance":"Source requires open/dup/close; file is created in a temporary directory owned by this run."},
    {"case_id":"MGL5-INF-0207","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0207","variant":"normal","fixture":{"soft_limit":32,"seed":207}},"fixture_provenance":"Source requires a low descriptor limit; RLIMIT_NOFILE is changed only in a child process and its temporary files are checked."},
    {"case_id":"MGL5-INF-0208","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0208","variant":"normal","fixture":{"mode":416,"seed":208}},"fixture_provenance":"Source literal octal mode 0640; file is private to a temporary directory."},
    {"case_id":"MGL5-INF-0209","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0209","variant":"normal","fixture":{"umask":23,"create_mode":438,"seed":209}},"fixture_provenance":"Source literal umask 0027; process umask is restored in a finally block."},
]

CONTROL_SPECS = {
    "MGL5-INF-0201": {
        "negative": {"fixture":{"os_release_path":"/__mgl5_missing_os_release__","seed":201},"expect":"d05-0201-negative"},
        "boundary": {"fixture":{"os_release_path":"/etc/os-release","seed":201,"boundary":True},"expect":"d05-0201-boundary"},
    },
    "MGL5-INF-0202": {
        "negative": {"fixture":{"exit_code":8,"seed":202},"expect":"d05-0202-negative"},
        "boundary": {"fixture":{"exit_code":0,"seed":202,"boundary":True},"expect":"d05-0202-boundary"},
    },
    "MGL5-INF-0203": {
        "negative": {"fixture":{"signal":"SIGKILL","seed":203},"expect":"d05-0203-negative"},
        "boundary": {"fixture":{"signal":"SIGTERM","seed":203,"boundary":True},"expect":"d05-0203-boundary"},
    },
    "MGL5-INF-0204": {
        "negative": {"fixture":{"signal":"SIGTERM","seed":204},"expect":"d05-0204-negative"},
        "boundary": {"fixture":{"clean_exit":True,"seed":204,"boundary":True},"expect":"d05-0204-boundary"},
    },
    "MGL5-INF-0205": {
        "negative": {"fixture":{"observe_zombie":True,"seed":205},"expect":"d05-0205-negative"},
        "boundary": {"fixture":{"reap_immediately":True,"seed":205,"boundary":True},"expect":"d05-0205-boundary"},
    },
    "MGL5-INF-0206": {
        "negative": {"fixture":{"closed_descriptor":True,"seed":206},"expect":"d05-0206-negative"},
        "boundary": {"fixture":{"payload_hex":"","seed":206,"boundary":True},"expect":"d05-0206-boundary"},
    },
    "MGL5-INF-0207": {
        "negative": {"fixture":{"soft_limit":2,"hard_limit":1,"seed":207},"expect":"d05-0207-negative"},
        "boundary": {"fixture":{"one_descriptor":True,"seed":207,"boundary":True},"expect":"d05-0207-boundary"},
    },
    "MGL5-INF-0208": {
        "negative": {"fixture":{"mode":384,"seed":208},"expect":"d05-0208-negative"},
        "boundary": {"fixture":{"mode":0,"seed":208,"boundary":True},"expect":"d05-0208-boundary"},
    },
    "MGL5-INF-0209": {
        "negative": {"fixture":{"umask":63,"seed":209},"expect":"d05-0209-negative"},
        "boundary": {"fixture":{"umask":511,"seed":209,"boundary":True},"expect":"d05-0209-boundary"},
    },
}
