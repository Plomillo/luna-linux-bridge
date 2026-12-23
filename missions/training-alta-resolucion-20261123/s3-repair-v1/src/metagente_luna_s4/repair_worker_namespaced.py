"""Namespaced local repair worker for C05 repair profile LOCAL_NAMESPACED_READONLY_V1.

The parent starts this module through ``unshare -Urm --fork``. The worker
bind-mounts a run-owned ephemeral file read-only inside its private mount
namespace, verifies the namespace identity differs from the injected host
namespace, then delegates to the ordinary one-shot C05 worker. It is not a
container sandbox and does not claim container certification.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys

MS_RDONLY = 1
MS_REMOUNT = 32
MS_BIND = 4096


def _mount_readonly_file(path: str) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    encoded = path.encode("utf-8")
    if libc.mount(encoded, encoded, None, MS_BIND, None) != 0:
        raise OSError(ctypes.get_errno(), "bind mount failed", path)
    if libc.mount(
        encoded, encoded, None, MS_BIND | MS_REMOUNT | MS_RDONLY, None,
    ) != 0:
        raise OSError(ctypes.get_errno(), "read-only remount failed", path)


def main() -> int:
    try:
        profile = os.environ.get("MGL5_LOCAL_NAMESPACED_PROFILE")
        if profile != "LOCAL_NAMESPACED_READONLY_V1":
            raise RuntimeError("namespaced repair profile marker missing")
        source = os.environ.get("MGL5_RO_BIND_SOURCE")
        if not isinstance(source, str) or not os.path.isabs(source) or not os.path.isfile(source):
            raise RuntimeError("repair read-only bind source unavailable")
        host_namespace = os.environ.get("MGL5_HOST_MNT_NS")
        current = os.readlink("/proc/self/ns/mnt")
        if not isinstance(host_namespace, str) or current == host_namespace:
            raise RuntimeError("worker mount namespace did not diverge from host namespace")
        _mount_readonly_file(source)
    except Exception as exc:  # noqa: BLE001 - report startup failure as worker error
        json.dump(
            {"worker_error": f"namespaced repair worker setup failed: {type(exc).__name__}: {exc}"},
            sys.stdout, ensure_ascii=False, sort_keys=True,
        )
        sys.stdout.write("\n")
        return 1
    from metagente_luna_s4.worker import main as worker_main
    return worker_main()


if __name__ == "__main__":
    raise SystemExit(main())
