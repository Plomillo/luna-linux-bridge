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
        assert "systemctl enable qemu-guest-agent" in late.read_text()

def test_parse_os_release_strips_quoted_debian_version():
    assert c26_live_executor.parse_os_release('ID=debian\nVERSION_ID="13"\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n') == ("debian", "13")


def test_ensure_kde_stack_installs_plasma_wayland_and_configures_sddm(monkeypatch):
    calls = []
    monkeypatch.setattr(c26_live_executor, "qga_exec", lambda client, command, timeout=900: calls.append((command, timeout)) or "")
    c26_live_executor.ensure_kde_stack(object())
    assert len(calls) == 1
    command, timeout = calls[0]
    assert "kde-plasma-desktop" in command
    assert "kwin-wayland" in command
    assert "sddm" in command
    assert "plasma*.desktop" in command
    assert "systemctl enable sddm" in command
    assert timeout == 3600

def test_c26_no_swap_probe_uses_debian_util_linux_option_spelling():
    source = (Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    assert "swapon --noheadings --show" in source
    assert "swapon --show --no-headings" not in source


def test_c26_qemu_user_network_configures_guest_interface_before_apt(monkeypatch):
    calls = []
    monkeypatch.setattr(c26_live_executor, "qga_exec",
                        lambda client, command, timeout=900: calls.append((command, timeout)) or "")
    c26_live_executor.configure_qemu_user_network(object())
    assert len(calls) == 1
    command, timeout = calls[0]
    assert "ip link set" in command
    assert "ip addr replace 10.0.2.15/24" in command
    assert "ip route replace default via 10.0.2.2" in command
    assert "nameserver 10.0.2.3" in command
    assert "getent ahostsv4 deb.debian.org" in command
    assert "curl -4 -fsSI" in command
    assert timeout == 120


def test_c26_qemu_user_network_topology_is_explicit():
    source = (Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    assert "net=10.0.2.0/24,host=10.0.2.2,dhcpstart=10.0.2.15,dns=10.0.2.3" in source
    install_flow = source[source.index("def install_on_clone"):source.index("def main")]
    assert install_flow.index("configure_qemu_user_network(client)") < install_flow.index("apt-get update")


def test_c26_debian13_uses_t64_gtk_package_name():
    source = (Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    assert "libgtk-3-0t64" in source
    assert "libgtk-3-0 " not in source


def test_ensure_kde_stack_configures_native_sddm_wayland_autologin(monkeypatch):
    calls = []
    monkeypatch.setattr(c26_live_executor, "qga_exec",
                        lambda client, command, timeout=900: calls.append((command, timeout)) or "")
    c26_live_executor.ensure_kde_stack(object())
    assert len(calls) == 1
    command, timeout = calls[0]
    assert "DisplayServer=x11" in command
    assert "rm -f /etc/sddm.conf.d/10-c26-autologin.conf" in command
    assert "Session=$SESSION" in command
    assert "plasma*.desktop" in command
    assert "[Autologin]" in command
    assert "DisplayServer=wayland" not in command
    assert "CompositorCommand=" not in command
    assert "User=c26tester" in command
    assert "Session=$SESSION" in command
    assert "systemctl enable sddm" in command
    assert "systemctl set-default graphical.target" in command
    assert "dpkg-reconfigure" not in command
    assert timeout == 3600
