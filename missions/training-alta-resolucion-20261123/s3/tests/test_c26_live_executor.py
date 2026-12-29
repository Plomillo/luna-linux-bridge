import json
import socket
import threading
from pathlib import Path

import sys

S3 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(S3 / "runtime" / "custoszv12"))
import c26_live_executor


def test_qga_client_skips_guest_agent_greeting_and_receives_command_response(tmp_path):
    socket_path = tmp_path / "qga.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(socket_path))
    server.listen(1)
    observed = {}

    def serve():
        conn, _ = server.accept()
        with conn:
            conn.sendall(b'{"QGA":{"version":"1.0"}}\n')
            request = b""
            while b"\n" not in request:
                request += conn.recv(4096)
            observed.update(json.loads(request.split(b"\n", 1)[0].decode()))
            conn.sendall(b'{"return":{}}\n')

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    client = c26_live_executor.QGAClient(socket_path)
    try:
        assert client.call("guest-ping") == {}
    finally:
        client.close()
        server.close()
    thread.join(timeout=5)
    assert observed == {"execute": "guest-ping"}


def test_c26_preseed_is_explicitly_no_swap_and_native_wayland(tmp_path):
    preseed = Path("/var/lib/custosz/tmp/c26/preseed.cfg")
    late = Path("/var/lib/custosz/tmp/c26/late-command.sh")
    if preseed.exists() and late.exists():
        assert "c26-root ::" in preseed.read_text()
        assert "partman-auto/choose_recipe select c26-root" in preseed.read_text()
        assert "passwd -d c26tester" in late.read_text()
        assert "Session=plasmawayland.desktop" in late.read_text()
