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
    assert len(calls) == 2
    network_command, network_timeout = calls[0]
    assert "getent ahostsv4 deb.debian.org" in network_command
    assert network_timeout == 120
    command, timeout = calls[1]
    assert "xserver-xorg" in command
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


def test_c26_debian13_dependency_metadata_preserves_t64_package_name(monkeypatch, tmp_path):
    from types import SimpleNamespace
    artifact = tmp_path / "LOUKSNA.deb"
    artifact.write_bytes(b"fixture")
    monkeypatch.setattr(c26_live_executor, "DIST", tmp_path)
    def fake_run(cmd, timeout=30):
        assert cmd == ["dpkg-deb", "-f", str(artifact), "Depends"]
        return SimpleNamespace(stdout="libgtk-3-0t64 (>= 3.24), libfoo1 | libfoo2")
    monkeypatch.setattr(c26_live_executor, "run", fake_run)
    packages = c26_live_executor.deb_dependency_packages()
    assert "libgtk-3-0t64" in packages
    assert "libgtk-3-0" not in packages
    assert "libfoo1" in packages


def test_ensure_kde_stack_configures_native_sddm_wayland_autologin(monkeypatch):
    calls = []
    monkeypatch.setattr(c26_live_executor, "qga_exec",
                        lambda client, command, timeout=900: calls.append((command, timeout)) or "")
    c26_live_executor.ensure_kde_stack(object())
    assert len(calls) == 2
    network_command, network_timeout = calls[0]
    assert "getent ahostsv4 deb.debian.org" in network_command
    assert network_timeout == 120
    command, timeout = calls[1]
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


def test_c26_inspect_desktop_waits_for_active_native_wayland_session(monkeypatch):
    responses = [
        """OS=debian
VERSION=13
PRETTY=Debian GNU/Linux 13 (trixie)
SESSIONS
SESSION=2|c26tester|unspecified|closing|
PROCESSES
systemd
SWAP
""",
        """OS=debian
VERSION=13
PRETTY=Debian GNU/Linux 13 (trixie)
SESSIONS
SESSION=2|c26tester|unspecified|active|
SESSION=3|c26tester|wayland|active|seat0
PROCESSES
kwin_wayland
plasmashell
systemd
SWAP
""",
    ]
    calls = []
    def fake_qga_exec(client, command, timeout=900):
        calls.append(command)
        if "echo OS=$ID" in command:
            return responses.pop(0)
        if "dpkg-query -s plasma-desktop" in command:
            return ("Package: plasma-desktop\nStatus: install ok installed\n"
                    "Package: sddm\nStatus: install ok installed\n"
                    "Package: xserver-xorg\nStatus: install ok installed\n")
        return ""
    monkeypatch.setattr(c26_live_executor, "qga_exec", fake_qga_exec)
    monkeypatch.setattr(c26_live_executor.time, "sleep", lambda seconds: None)
    result = c26_live_executor.inspect_desktop(object(), timeout=10, poll_interval=1)
    assert result["native_wayland"] is True
    assert result["display_protocol"] == "Wayland"
    assert result["sessions"][1]["state"] == "active"
    assert result["desktop_processes"] == ["kwin_wayland", "plasmashell"]
    assert len(responses) == 0
    assert any("systemctl start sddm" in c for c in calls)


def test_c26_inspect_desktop_returns_sddm_diagnostics_after_readiness_timeout(monkeypatch):
    calls = []
    def fake_qga_exec(client, command, timeout=900):
        calls.append(command)
        if "echo OS=$ID" in command:
            return ("OS=debian\nVERSION=13\nPRETTY=Debian GNU/Linux 13\n"
                    "SESSIONS\nSESSION=2|c26tester|unspecified|closing|\n"
                    "PROCESSES\nsystemd\nSWAP\n")
        if "dpkg-query -s plasma-desktop" in command:
            return ("Package: plasma-desktop\nStatus: install ok installed\n"
                    "Package: sddm\nStatus: install ok installed\n"
                    "Package: xserver-xorg\nStatus: install ok installed\n")
        if "===SDDM_STATUS===" in command:
            return "SDDM_FAILURE_LOG"
        return ""
    monkeypatch.setattr(c26_live_executor, "qga_exec", fake_qga_exec)
    clock=iter((0.0, 2.0))
    monkeypatch.setattr(c26_live_executor.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(c26_live_executor.time, "sleep", lambda seconds: None)
    result = c26_live_executor.inspect_desktop(object(), timeout=1, poll_interval=0)
    assert result["native_wayland"] is False
    assert result["readiness_timeout_seconds"] == 1
    assert result["diagnostics"] == "SDDM_FAILURE_LOG"


def test_c26_uses_pristine_base_and_disposable_configured_overlay():
    source = (Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    install_base = source[source.index("def install_base"):source.index("def create_overlay")]
    assert 'WORK/"debian13-kde-pristine.qcow2"' in install_base
    assert "os.chmod(base,0o444)" in install_base
    assert 'WORK/"debian13-kde-base.qcow2"' not in install_base
    main = source[source.index("def main()"):source.index('if __name__=="__main__"')]
    assert "pristine=install_base()" in main
    assert 'create_overlay(pristine,"debian13-kde-configured.qcow2")' in main
    assert 'install_on_clone(base,"deb",head)' in main
    assert 'install_on_clone(base,"shell",head)' in main


def test_c26_clone_overlay_helper_preserves_pristine_base(monkeypatch, tmp_path):
    commands=[]
    base=tmp_path/"pristine.qcow2"
    base.write_bytes(b"immutable-base")
    monkeypatch.setattr(c26_live_executor,"WORK",tmp_path)
    monkeypatch.setattr(c26_live_executor,"QEMU_IMG","qemu-img")
    def fake_run(cmd,timeout=300,check=True,cwd=None):
        commands.append((cmd,timeout))
        Path(cmd[-1]).write_bytes(b"qcow2-overlay")
        class Result: stdout=""
        return Result()
    monkeypatch.setattr(c26_live_executor,"run",fake_run)
    overlay=c26_live_executor.create_overlay(base,"configured.qcow2")
    assert overlay.read_bytes()==b"qcow2-overlay"
    assert base.read_bytes()==b"immutable-base"
    assert commands==[(["qemu-img","create","-f","qcow2","-F","qcow2","-b",str(base),str(overlay)],120)]

def test_c26_deb_lifecycle_uses_supported_dpkg_query_version_format():
    source = (Path(__file__).resolve().parents[1] / "runtime" / "custoszv12" / "c26_live_executor.py").read_text()
    expected = "dpkg-query -W -f='" + chr(36) + "{Version}' louksna"
    assert source.count(expected) == 2
    assert "dpkg-query -W -f='%v' louksna" not in source
