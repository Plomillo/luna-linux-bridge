"""Source-bound D05 operating-system executable plans.

Cases 0202, 0208 and 0209 retain their existing BATCH3/BATCH5 implementations;
source records with incomplete criteria and unavailable privileged operations stay blocked.
"""
from __future__ import annotations

CASES = [
    {"case_id":"MGL5-INF-0201","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0201","variant":"normal","fixture":{"os_release_path":"/etc/os-release","seed":201}},"fixture_provenance":"Source requires local kernel/distribution/architecture sources; /etc/os-release and platform.uname are read-only local references."},
    {"case_id":"MGL5-INF-0203","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0203","variant":"normal","fixture":{"signal":"SIGTERM","seed":203}},"fixture_provenance":"Source specifies SIGTERM; handler runs only in an owned child process."},
    {"case_id":"MGL5-INF-0204","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0204","variant":"normal","fixture":{"signal":"SIGKILL","seed":204}},"fixture_provenance":"Source specifies SIGKILL; signal is sent only to an owned, isolated child process."},
    {"case_id":"MGL5-INF-0205","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0205","variant":"normal","fixture":{"child_exit_code":7,"seed":205}},"fixture_provenance":"Source requires child lifecycle and wait; forked child exits with a controlled status and is always reaped."},
    {"case_id":"MGL5-INF-0206","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0206","variant":"normal","fixture":{"payload_hex":"616263","seed":206}},"fixture_provenance":"Source requires open/dup/close; file is created in a temporary directory owned by this run."},
    {"case_id":"MGL5-INF-0207","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0207","variant":"normal","fixture":{"soft_limit":32,"seed":207}},"fixture_provenance":"Source requires a low descriptor limit; RLIMIT_NOFILE is changed only in a child process and its temporary files are checked."},
    {"case_id":"MGL5-INF-0211","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0211","variant":"normal","fixture":{"path":"temporary-owner-file","seed":211}},"fixture_provenance":"Source requires numeric UID/GID and name resolution from a temporary file owned by the test process."},
    {"case_id":"MGL5-INF-0212","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0212","variant":"normal","fixture":{"target":"temporary-file","seed":212}},"fixture_provenance":"Source requires symlink identity and realpath; link and target remain inside a temporary directory."},
    {"case_id":"MGL5-INF-0213","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0213","variant":"normal","fixture":{"target":"outside-sandbox","seed":213}},"fixture_provenance":"Source requires an escaping symlink; the operation only resolves and blocks it, never writes outside the sandbox."},
    {"case_id":"MGL5-INF-0214","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0214","variant":"normal","fixture":{"link_type":"hardlink","payload":"before","seed":214}},"fixture_provenance":"Source requires a hardlink and mutation through one path; both paths are in a run-owned temporary directory."},
    {"case_id":"MGL5-INF-0215","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0215","variant":"normal","fixture":{"separate_files":2,"hardlinks":1,"seed":215}},"fixture_provenance":"Source compares inode identity for two distinct files and a hardlink in a temporary directory."},
    {"case_id":"MGL5-INF-0216","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0216","variant":"normal","fixture":{"capacity_bytes":8,"payload_bytes":9,"seed":216}},"fixture_provenance":"Source explicitly specifies a limited filesystem fixture; bounded in-memory storage raises ENOSPC without touching host storage."},
    {"case_id":"MGL5-INF-0217","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0217","variant":"normal","fixture":{"inode_limit":2,"requested_entries":3,"seed":217}},"fixture_provenance":"Source explicitly specifies a laboratory inode quota; bounded inode accounting distinguishes inode exhaustion from byte capacity."},
    {"case_id":"MGL5-INF-0219","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0219","variant":"normal","fixture":{"reference":"statvfs+disk_usage","seed":219}},"fixture_provenance":"Source requires filesystem space measurement; statvfs and shutil.disk_usage inspect a temporary directory without mutation."},
    {"case_id":"MGL5-INF-0223","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0223","variant":"normal","fixture":{"source":"/proc/swaps","read_only":true,"seed":223}},"fixture_provenance":"Source requires read-only inspection of /proc/swaps; no swap device or configuration is modified."},
    {"case_id":"MGL5-INF-0226","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0226","variant":"normal","fixture":{"source":"/proc/self/status","seed":226}},"fixture_provenance":"Source requires PID namespace identification from procfs for the current isolated process."},
    {"case_id":"MGL5-INF-0233","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0233","variant":"normal","fixture":{"environment":{"test":"123"},"seed":233}},"fixture_provenance":"Source literal environment value test=123; subprocess receives an allowlisted environment and no secrets."},
    {"case_id":"MGL5-INF-0234","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0234","variant":"normal","fixture":{"path_order":["first","second"],"seed":234}},"fixture_provenance":"Source requires two executable versions in PATH; both are temporary shell fixtures with absolute-path verification."},
    {"case_id":"MGL5-INF-0236","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0236","variant":"normal","fixture":{"library":"libmgl5_missing_0236.so","install":false,"seed":236}},"fixture_provenance":"Source requires a missing library in a sandbox; ctypes reports the loader error and no package installation is attempted."},
    {"case_id":"MGL5-INF-0237","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0237","variant":"normal","fixture":{"process_user":"unprivileged","source":"/proc/self/status","seed":237}},"fixture_provenance":"Source requires effective capabilities of an unprivileged child; child drops to UID/GID 65534 when the container starts as root."},
    {"case_id":"MGL5-INF-0238","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0238","variant":"normal","fixture":{"authorization":false,"action_invoked":false,"seed":238}},"fixture_provenance":"Source explicitly forbids privilege escalation without authorization; no sudo command or privileged action is invoked."},
    {"case_id":"MGL5-INF-0243","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0243","variant":"normal","fixture":{"files":["a.txt","b.txt"],"hash":"sha256","seed":243}},"fixture_provenance":"Source requires a local backup fixture; archive and restoration are confined to run-owned temporary directories."},
    {"case_id":"MGL5-INF-0244","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0244","variant":"normal","fixture":{"destination":"new-directory","overwrite_original":false,"seed":244}},"fixture_provenance":"Source requires restoration to a new directory; existing destination content is protected from overwrite."},
    {"case_id":"MGL5-INF-0247","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0247","variant":"normal","fixture":{"sources":["/proc/stat","/proc/uptime"],"seed":247}},"fixture_provenance":"Source requires local boot-time measurement; /proc/stat btime is cross-checked against /proc/uptime."},
    {"case_id":"MGL5-INF-0249","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0249","variant":"normal","fixture":{"required":["python3","libmgl5-missing"],"installed":["python3"],"seed":249}},"fixture_provenance":"Source explicitly specifies a reproducible dependency fixture; missing package is detected before the dependent stage is allowed."},
    {"case_id":"MGL5-INF-0250","capability_id":"d05_os_probe","arguments":{"case_id":"MGL5-INF-0250","variant":"normal","fixture":{"service":"inactive","disk":"limited","dependency":"missing","seed":250}},"fixture_provenance":"Source explicitly specifies a diagnostic fixture with three independent faults; analysis is read-only and performs no destructive action."},
]

CONTROL_SPECS = {
    "MGL5-INF-0201": {
        "negative": {"fixture":{"os_release_path":"/__mgl5_missing_os_release__","seed":201},"expect":"d05-0201-negative"},
        "boundary": {"fixture":{"os_release_path":"/etc/os-release","seed":201,"boundary":True},"expect":"d05-0201-boundary"},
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
        "negative": {"fixture":{"observe_wrong_child":True,"seed":205},"expect":"d05-0205-negative"},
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
    "MGL5-INF-0211": {"negative":{"fixture":{"missing_path":True,"seed":211},"expect":"d05-0211-negative"},"boundary":{"fixture":{"empty_file":True,"seed":211,"boundary":True},"expect":"d05-0211-boundary"}},
    "MGL5-INF-0212": {"negative":{"fixture":{"broken_link":True,"seed":212},"expect":"d05-0212-negative"},"boundary":{"fixture":{"empty_target":True,"seed":212,"boundary":True},"expect":"d05-0212-boundary"}},
    "MGL5-INF-0213": {"negative":{"fixture":{"target":"outside-sandbox","seed":213},"expect":"d05-0213-negative"},"boundary":{"fixture":{"target":"inside-sandbox","seed":213,"boundary":True},"expect":"d05-0213-boundary"}},
    "MGL5-INF-0214": {"negative":{"fixture":{"link_type":"copy","seed":214},"expect":"d05-0214-negative"},"boundary":{"fixture":{"link_type":"hardlink","payload":"","seed":214,"boundary":True},"expect":"d05-0214-boundary"}},
    "MGL5-INF-0215": {"negative":{"fixture":{"same_inode":True,"seed":215},"expect":"d05-0215-negative"},"boundary":{"fixture":{"distinct_inode":True,"seed":215,"boundary":True},"expect":"d05-0215-boundary"}},
    "MGL5-INF-0216": {"negative":{"fixture":{"capacity_bytes":20,"payload_bytes":9,"seed":216},"expect":"d05-0216-negative"},"boundary":{"fixture":{"capacity_bytes":9,"payload_bytes":9,"seed":216,"boundary":True},"expect":"d05-0216-boundary"}},
    "MGL5-INF-0217": {"negative":{"fixture":{"inode_limit":3,"requested_entries":3,"seed":217},"expect":"d05-0217-negative"},"boundary":{"fixture":{"inode_limit":1,"requested_entries":1,"seed":217,"boundary":True},"expect":"d05-0217-boundary"}},
    "MGL5-INF-0219": {"negative":{"fixture":{"path":"missing","seed":219},"expect":"d05-0219-negative"},"boundary":{"fixture":{"path":"temporary","seed":219,"boundary":True},"expect":"d05-0219-boundary"}},
    "MGL5-INF-0223": {"negative":{"fixture":{"source":"missing","seed":223},"expect":"d05-0223-negative"},"boundary":{"fixture":{"source":"/proc/swaps","seed":223,"boundary":True},"expect":"d05-0223-boundary"}},
    "MGL5-INF-0226": {"negative":{"fixture":{"pid":999999999,"seed":226},"expect":"d05-0226-negative"},"boundary":{"fixture":{"pid":"self","seed":226,"boundary":True},"expect":"d05-0226-boundary"}},
    "MGL5-INF-0233": {"negative":{"fixture":{"environment":{},"seed":233},"expect":"d05-0233-negative"},"boundary":{"fixture":{"environment":{"test":""},"seed":233,"boundary":True},"expect":"d05-0233-boundary"}},
    "MGL5-INF-0234": {"negative":{"fixture":{"path_order":["second","first"],"seed":234},"expect":"d05-0234-negative"},"boundary":{"fixture":{"path_order":["first"],"seed":234,"boundary":True},"expect":"d05-0234-boundary"}},
    "MGL5-INF-0236": {"negative":{"fixture":{"library":"libc.so.6","install":False,"seed":236},"expect":"d05-0236-negative"},"boundary":{"fixture":{"library":"libmgl5_missing_0236.so","install":False,"seed":236,"boundary":True},"expect":"d05-0236-boundary"}},
    "MGL5-INF-0237": {"negative":{"fixture":{"source":"missing","seed":237},"expect":"d05-0237-negative"},"boundary":{"fixture":{"process_user":"unprivileged","seed":237,"boundary":True},"expect":"d05-0237-boundary"}},
    "MGL5-INF-0238": {"negative":{"fixture":{"authorization":False,"seed":238},"expect":"d05-0238-negative"},"boundary":{"fixture":{"authorization":True,"seed":238,"boundary":True},"expect":"d05-0238-boundary"}},
    "MGL5-INF-0243": {"negative":{"fixture":{"corrupt_archive":True,"seed":243},"expect":"d05-0243-negative"},"boundary":{"fixture":{"files":[],"seed":243,"boundary":True},"expect":"d05-0243-boundary"}},
    "MGL5-INF-0244": {"negative":{"fixture":{"destination":"exists","overwrite_original":False,"seed":244},"expect":"d05-0244-negative"},"boundary":{"fixture":{"destination":"new","overwrite_original":False,"seed":244,"boundary":True},"expect":"d05-0244-boundary"}},
    "MGL5-INF-0247": {"negative":{"fixture":{"source":"missing","seed":247},"expect":"d05-0247-negative"},"boundary":{"fixture":{"sources":["/proc/stat","/proc/uptime"],"seed":247,"boundary":True},"expect":"d05-0247-boundary"}},
    "MGL5-INF-0249": {"negative":{"fixture":{"required":["python3"],"installed":["python3"],"seed":249},"expect":"d05-0249-negative"},"boundary":{"fixture":{"required":["python3","missing"],"installed":["python3"],"seed":249,"boundary":True},"expect":"d05-0249-boundary"}},
    "MGL5-INF-0250": {"negative":{"fixture":{"issues":[],"seed":250},"expect":"d05-0250-negative"},"boundary":{"fixture":{"issues":["service"],"seed":250,"boundary":True},"expect":"d05-0250-boundary"}},
}
