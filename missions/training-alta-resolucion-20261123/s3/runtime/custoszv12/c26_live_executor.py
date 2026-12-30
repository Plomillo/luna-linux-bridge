from __future__ import annotations
import base64,hashlib,io,json,os,pathlib,re,shlex,shutil,socket,subprocess,sys,tarfile,time,uuid

ROOT=pathlib.Path(os.environ.get("CUSTOSZ_REPO_ROOT","/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222"))
S3=ROOT/"missions/training-alta-resolucion-20261123/s3"
sys.path.insert(0,str(S3/"runtime"/"louksna-agent"))
REPORTS=pathlib.Path(os.environ.get("CUSTOSZ_REPORT_DIR","/var/lib/custosz/reports"))
DIST=REPORTS/"dist"
WORK_ROOT=pathlib.Path("/var/lib/custosz/tmp/c26")
def task_workspace(task_id):
    value=str(task_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",value):
        raise ValueError("C26_TASK_ID_INVALID_FOR_WORKSPACE")
    return WORK_ROOT/"runs"/value
TASK_ID=os.environ.get("CUSTOSZ_TASK_ID","manual")
WORK=task_workspace(TASK_ID)
BASE_WORK=WORK_ROOT/"base"
PRISTINE_BASE=WORK_ROOT/"debian13-kde-pristine.qcow2"
ISO=pathlib.Path("/var/lib/custosz/iso/debian-13.8.0-amd64-netinst.iso")
ISO_SHA256="3770c7a54890f7574a68a8b402e553806a81d6bccfb379554caad3a9a857931e"
EVIDENCE_ROOT=pathlib.Path(os.environ.get("CUSTOSZ_C26_EVIDENCE_DIR","/var/lib/custosz/evidence/C26/live"))
QEMU=shutil.which("qemu-system-x86_64")
QEMU_IMG=shutil.which("qemu-img")
QEMU_ACCELERATORS_USED=[]

def qemu_acceleration_args(accelerator):
    if accelerator=="kvm":return ["-accel","kvm","-cpu","host"]
    if accelerator=="tcg":return ["-accel","tcg,thread=multi","-cpu","max"]
    raise ValueError("C26_QEMU_ACCELERATOR_UNSUPPORTED:"+str(accelerator))


class QGAClient:
    def __init__(self,path:pathlib.Path):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(20);self.sock.connect(str(path));self.buf=b""
    def close(self):
        try:self.sock.close()
        except OSError:pass
    def _recv(self):
        while True:
            if b"\n" in self.buf:
                line,self.buf=self.buf.split(b"\n",1)
                if not line:continue
                msg=json.loads(line.decode("utf-8"))
                if "QGA" in msg:continue
                return msg
            chunk=self.sock.recv(65536)
            if not chunk:raise ConnectionError("QGA_SOCKET_CLOSED")
            self.buf+=chunk
    def call(self,name,args=None):
        payload={"execute":name}
        if args is not None:payload["arguments"]=args
        self.sock.sendall(json.dumps(payload,separators=(",",":")).encode()+b"\n")
        result=self._recv()
        if "error" in result:raise RuntimeError("QGA_"+name+":"+json.dumps(result["error"],sort_keys=True))
        if "return" not in result:raise RuntimeError("QGA_INVALID_RESPONSE:"+json.dumps(result,sort_keys=True))
        return result["return"]

def run(cmd,timeout=300,check=True,cwd=None):
    p=subprocess.run(cmd,cwd=cwd,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=False)
    if check and p.returncode:
        raise RuntimeError("COMMAND_FAILED:"+str(cmd)+":"+str(p.returncode)+":"+(p.stdout+"\n"+p.stderr)[-3000:])
    return p

def sha(path):
    if isinstance(path,(bytes,bytearray,memoryview)):
        return hashlib.sha256(bytes(path)).hexdigest()
    h=hashlib.sha256()
    with pathlib.Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def deb_dependency_packages()->list[str]:
    raw=run(["dpkg-deb","-f",str(DIST/"LOUKSNA.deb"),"Depends"],timeout=30).stdout.strip()
    packages=[]
    for item in raw.split(","):
        item=item.strip().split("|",1)[0].strip()
        item=item.split("(",1)[0].strip()
        if item:packages.append(item)
    if not packages:raise RuntimeError("C26_DEB_DEPENDENCY_METADATA_EMPTY")
    return sorted(set(packages))

def parse_os_release(text):
    values={}
    for line in text.splitlines():
        if "=" not in line:continue
        key,value=line.split("=",1)
        if key in {"ID","VERSION_ID"}:
            values[key]=value.strip().strip('"').strip("'")
    return values.get("ID",""),values.get("VERSION_ID","")

def ensure_kde_stack(client):
    # The installer may leave DHCP state unusable after its reboot. Establish and
    # verify guest connectivity before apt operations rather than hiding the cause.
    configure_qemu_user_network(client)
    command = """set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update >/var/log/c26-kde-update.log 2>&1
apt-get install -y xserver-xorg kde-plasma-desktop plasma-workspace kwin-wayland sddm >/var/log/c26-kde-install.log 2>&1
systemctl disable gdm3 || true
passwd -d c26tester || true
install -d -m 0755 /etc/sddm.conf.d
# The Debian 13 headless VM's Wayland SDDM greeter exits with HELPER_TTY_ERROR.
# Keep the display manager on X11 while the selected Plasma session stays native Wayland.
rm -f /etc/sddm.conf.d/10-c26-autologin.conf
SESSION="$(find /usr/share/wayland-sessions -maxdepth 1 -type f -iname '*plasma*.desktop' -printf '%f\n' | head -1)"
test -n "$SESSION"
cat > /etc/sddm.conf.d/10-c26-wayland-autologin.conf <<SDDM
[General]
DisplayServer=x11

[Autologin]
User=c26tester
Session=$SESSION
Relogin=false
SDDM
systemctl unmask sddm || true
systemctl enable sddm
systemctl set-default graphical.target
systemctl daemon-reload
systemctl restart sddm || true
"""
    qga_exec(client,command,timeout=3600)

def write_json(path,data):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    os.replace(tmp,path);os.chmod(path,0o644)

def qga_exec(client,command,timeout=900):
    start=client.call("guest-exec",{"path":"/bin/sh","arg":["-lc",command],"capture-output":True})
    pid=int(start["pid"]);deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        status=client.call("guest-exec-status",{"pid":pid})
        if status.get("exited"):
            out=base64.b64decode(status.get("out-data","") or "").decode("utf-8",errors="replace")
            err=base64.b64decode(status.get("err-data","") or "").decode("utf-8",errors="replace")
            code=int(status.get("exitcode",0))
            if code:
                command_id=hashlib.sha256(command.encode("utf-8")).hexdigest()
                diagnostic=(out+"\n"+err)[-3000:]
                raise RuntimeError("GUEST_COMMAND_FAILED:"+str(code)+":COMMAND_SHA256="+command_id+
                    ":COMMAND_PREFIX="+command[:180].replace("\n","\\n")+":OUTPUT="+diagnostic)
            return out
        time.sleep(2)
    raise TimeoutError("GUEST_COMMAND_TIMEOUT:"+command[:160])

def wait_pid(proc,timeout,serial):
    deadline=time.monotonic()+timeout
    while proc.poll() is None and time.monotonic()<deadline:time.sleep(3)
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        tail=pathlib.Path(serial).read_text(errors="replace")[-4000:] if pathlib.Path(serial).exists() else ""
        raise TimeoutError("QEMU_GUEST_TIMEOUT:"+tail)
    if proc.returncode not in (0,None):
        tail=pathlib.Path(serial).read_text(errors="replace")[-4000:] if pathlib.Path(serial).exists() else ""
        raise RuntimeError("QEMU_EXIT_NONZERO:"+str(proc.returncode)+":"+tail)

def qemu_start(disk,vm_uuid,serial,ga_socket,with_hostshare=True,installer=False):
    for p in (pathlib.Path(serial),pathlib.Path(ga_socket)):
        p.parent.mkdir(parents=True,exist_ok=True)
        try:p.unlink()
        except FileNotFoundError:pass
    from release_validator import detect_qemu_accelerator
    acceleration=detect_qemu_accelerator()["accelerator"]
    QEMU_ACCELERATORS_USED.append(acceleration)
    cmd=[QEMU,"-machine","q35",*qemu_acceleration_args(acceleration),"-m","2048","-smp","2",
         "-drive",f"file={disk},if=virtio,format=qcow2","-netdev","user,id=net0,net=10.0.2.0/24,host=10.0.2.2,dhcpstart=10.0.2.15,dns=10.0.2.3",
         "-device","virtio-net-pci,netdev=net0","-device","virtio-vga","-display","none",
         "-serial",f"file:{serial}","-monitor","none","-no-reboot","-uuid",vm_uuid]
    if installer:
        cmd += ["-cdrom",str(ISO),"-kernel",str(BASE_WORK/"vmlinuz"),"-initrd",str(BASE_WORK/"initrd.gz"),
                "-append","auto=true priority=critical preseed/url=http://10.0.2.2:8000/preseed.cfg console=ttyS0,115200n8"]
    else:
        cmd += ["-chardev",f"socket,path={ga_socket},server=on,wait=off,id=qga0",
                "-device","virtio-serial-pci","-device","virtserialport,chardev=qga0,name=org.qemu.guest_agent.0"]
        if with_hostshare:
            cmd += ["-fsdev",f"local,id=fsdev0,path={DIST},security_model=none,readonly=on",
                    "-device","virtio-9p-pci,fsdev=fsdev0,mount_tag=hostshare"]
    log=pathlib.Path(serial).with_suffix(".qemu.log").open("ab")
    try:
        # QEMU inherits the C26 executor process group. V12 can terminate this
        # exact group on lease loss, timeout or an operator stop.
        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,start_new_session=False)
    except Exception:
        log.close()
        raise
    return proc,log

def wait_qga(proc,sock_path,timeout=600):
    deadline=time.monotonic()+timeout
    last=None
    while time.monotonic()<deadline:
        if proc.poll() is not None:raise RuntimeError("QEMU_EXITED_BEFORE_GUEST_AGENT:"+str(proc.returncode))
        if pathlib.Path(sock_path).exists():
            client=None
            try:
                client=QGAClient(pathlib.Path(sock_path));client.call("guest-ping");return client
            except Exception as exc:
                last=exc
                if client:client.close()
        time.sleep(3)
    raise TimeoutError("QGA_NOT_READY:"+str(last))

def stop_vm(proc,client,log):
    if client:
        try:qga_exec(client,"systemctl poweroff",timeout=30)
        except Exception:pass
        client.close()
    try:proc.wait(timeout=90)
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
    try:log.close()
    except Exception:pass

def install_base():
    WORK.mkdir(parents=True,exist_ok=True)
    BASE_WORK.mkdir(parents=True,exist_ok=True)
    if not QEMU or not QEMU_IMG:raise RuntimeError("QEMU_OR_QEMU_IMG_MISSING")
    if not ISO.is_file() or sha(ISO)!=ISO_SHA256:raise RuntimeError("DEBIAN13_NETINST_ISO_SHA256_MISMATCH")
    # The pristine Debian base is shared and immutable; all VM overlays, logs
    # and sockets created for an execution are scoped to this task.
    preseed=BASE_WORK/"preseed.cfg";late=BASE_WORK/"late-command.sh"
    for name,target in (("preseed.cfg",preseed),("late-command.sh",late)):
        source=WORK_ROOT/name
        if not target.is_file() and source.is_file():shutil.copy2(source,target)
    if not preseed.is_file() or not late.is_file():raise RuntimeError("C26_PRESEED_FILES_MISSING")
    if "c26-root ::" not in preseed.read_text() or "systemctl enable qemu-guest-agent" not in late.read_text():
        raise RuntimeError("C26_PRESEED_NO_SWAP_OR_GUEST_AGENT_GUARD_MISSING")
    for iso_path,out in (("/install.amd/vmlinuz",BASE_WORK/"vmlinuz"),("/install.amd/initrd.gz",BASE_WORK/"initrd.gz")):
        if not out.is_file():run(["xorriso","-osirrox","on","-indev",str(ISO),"-extract",iso_path,str(out)],timeout=120)
    # Keep the ISO-installed Debian image pristine across C26 retries.
    # KDE/SDDM configuration and autologin are applied only to a disposable overlay.
    base=PRISTINE_BASE
    if base.exists():
        info=run([QEMU_IMG,"info","--output=json",str(base)],timeout=120)
        try:meta=json.loads(info.stdout)
        except Exception:meta={}
        if meta.get("format")=="qcow2" and int(meta.get("virtual-size",0))>=24*1024**3 and base.stat().st_size>1_000_000_000:
            os.chmod(base,0o444)
            return base
        base.unlink()
    run([QEMU_IMG,"create","-f","qcow2",str(base),"24G"],timeout=120)
    server_log=(BASE_WORK/"preseed-http.log").open("ab")
    server=subprocess.Popen([sys.executable,"-m","http.server","8000","--bind","0.0.0.0","--directory",str(WORK_ROOT)],
        stdout=server_log,stderr=subprocess.STDOUT,start_new_session=False)
    try:
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            try:
                with socket.create_connection(("127.0.0.1",8000),timeout=2):break
            except OSError:time.sleep(1)
        else:raise RuntimeError("C26_PRESEED_HTTP_SERVER_NOT_READY")
        serial=BASE_WORK/"debian13-install.serial.log"
        proc,log=qemu_start(base,str(uuid.uuid4()),serial,BASE_WORK/"install-ga.sock",installer=True)
        wait_pid(proc,3600,serial);log.close()
        if not base.is_file() or base.stat().st_size<100_000_000:raise RuntimeError("C26_DEBIAN_BASE_DISK_INVALID")
        serial_text=serial.read_text(errors="replace")[-12000:] if serial.exists() else ""
        if "Installation complete" not in serial_text and "reboot" not in serial_text.lower():
            raise RuntimeError("C26_DEBIAN_INSTALLER_COMPLETION_NOT_EVIDENCED:"+serial_text[-3000:])
    finally:
        server.terminate()
        try:server.wait(timeout=5)
        except subprocess.TimeoutExpired:server.kill();server.wait(timeout=5)
        server_log.close()
    os.chmod(base,0o444)
    return base

def create_overlay(base,name):
    WORK.mkdir(parents=True,exist_ok=True)
    overlay=WORK/name
    if overlay.exists():overlay.unlink()
    run([QEMU_IMG,"create","-f","qcow2","-F","qcow2","-b",str(base),str(overlay)],timeout=120)
    return overlay

def boot_vm(disk,name,vm_uuid):
    ga=WORK/(name+".qga.sock");serial=WORK/(name+".serial.log")
    proc,log=qemu_start(disk,vm_uuid,serial,ga)
    client=wait_qga(proc,ga,timeout=600)
    return proc,client,log,ga,serial

def configure_qemu_user_network(client):
    command = """set -eu
IFACE="$(ip -o link show | awk -F': ' '$2 !~ /^lo$/ {print $2; exit}')"
[ -n "$IFACE" ] || { echo C26_QEMU_GUEST_INTERFACE_NOT_FOUND; exit 41; }
ip link set "$IFACE" up
ip addr replace 10.0.2.15/24 dev "$IFACE"
ip route replace default via 10.0.2.2 dev "$IFACE"
echo 'nameserver 10.0.2.3' > /etc/resolv.conf
getent ahostsv4 deb.debian.org >/dev/null || { echo C26_QEMU_USER_DNS_FAILED; exit 42; }
curl -4 -fsSI --connect-timeout 10 --max-time 30 https://deb.debian.org/debian/ >/dev/null || { echo C26_QEMU_USER_HTTP_FAILED; exit 43; }
"""
    try:
        qga_exec(client, command, timeout=120)
    except Exception as exc:
        raise RuntimeError("C26_QEMU_USER_NETWORK_PREFLIGHT_FAILED:" + str(exc)) from exc

def inspect_desktop(client, timeout=180, poll_interval=5):
    qga_exec(client,"systemctl start sddm || true",timeout=60)
    guest_report = """set +e
. /etc/os-release
echo OS=$ID
echo VERSION=$VERSION_ID
echo PRETTY=$PRETTY_NAME
echo SESSIONS
for s in $(loginctl list-sessions --no-legend | awk '$3=="c26tester"{print $1}'); do
  name="$(loginctl show-session "$s" -p Name --value 2>/dev/null)"
  type="$(loginctl show-session "$s" -p Type --value 2>/dev/null)"
  state="$(loginctl show-session "$s" -p State --value 2>/dev/null)"
  seat="$(loginctl show-session "$s" -p Seat --value 2>/dev/null)"
  printf 'SESSION=%s|%s|%s|%s|%s\n' "$s" "$name" "$type" "$state" "$seat"
done
echo PROCESSES
ps -u c26tester -o comm= 2>/dev/null | sort -u
echo SWAP
swapon --noheadings --show
"""
    deadline=time.monotonic()+max(1,timeout)
    result=None
    while True:
        raw=qga_exec(client,guest_report,timeout=120)
        lines=raw.splitlines()
        os_line=next((x for x in lines if x.startswith("OS=")), "")
        ver_line=next((x for x in lines if x.startswith("VERSION=")), "")
        pretty=next((x[7:] for x in lines if x.startswith("PRETTY=")), "")
        sessions=[]
        for line in lines:
            if line.startswith("SESSION="):
                fields=line[8:].split("|",4)
                if len(fields)==5:
                    sessions.append({"id":fields[0],"name":fields[1],"type":fields[2],"state":fields[3],"seat":fields[4]})
        active_wayland=any(x["name"]=="c26tester" and x["type"]=="wayland" and x["state"]=="active" for x in sessions)
        processes={x.strip() for x in lines if x.strip() in {"kwin_wayland","plasmashell"}}
        kde=qga_exec(client,"dpkg-query -s plasma-desktop sddm xserver-xorg 2>/dev/null | grep -E '^(Package|Status):'",timeout=60)
        swap_index=lines.index("SWAP") if "SWAP" in lines else len(lines)
        no_swap=not any(x.strip() for x in lines[swap_index+1:])
        result={"os_id":os_line[3:] if os_line else None,"version_id":ver_line[8:] if ver_line else None,
            "pretty_name":pretty,"kde_packages":kde,
            "desktop":"KDE Plasma" if all(x in kde for x in ("Package: plasma-desktop","Package: sddm","Package: xserver-xorg")) and kde.count("Status: install ok installed")>=3 else None,
            "display_protocol":"Wayland" if active_wayland else None,
            "native_wayland":bool(active_wayland and {"kwin_wayland","plasmashell"}.issubset(processes)),
            "session_evidence":raw,"sessions":sessions,"desktop_processes":sorted(processes),"no_swap":no_swap}
        if result["native_wayland"] and result["version_id"]=="13" and result["desktop"]=="KDE Plasma" and no_swap:
            return result
        if time.monotonic()>=deadline:
            break
        time.sleep(max(0,poll_interval))
    diagnostics = """set +e
echo ===SDDM_STATUS===
systemctl status sddm --no-pager -l
echo ===SDDM_JOURNAL===
journalctl -b -u sddm --no-pager | tail -160
echo ===SESSION_JOURNAL===
journalctl -b --no-pager | grep -iE 'sddm|c26tester|startplasma|kwin_wayland|plasmashell|Xorg|pam|seat|session|failed' | tail -180
echo ===SESSION_LOGS===
for f in /home/c26tester/.local/share/sddm/wayland-session.log /home/c26tester/.local/share/sddm/xorg-session.log /home/c26tester/.xsession-errors; do echo ---$f; tail -100 "$f" 2>&1; done
echo ===XORG_LOG===
tail -100 /var/log/Xorg.0.log 2>&1
echo ===SWAP===
swapon --noheadings --show
"""
    try:
        result["diagnostics"]=qga_exec(client,diagnostics,timeout=120)[-16000:]
    except Exception as exc:
        result["diagnostics_error"]=str(exc)
    result["readiness_timeout_seconds"]=timeout
    return result

def guest_runtime_smoke(client,method,phase,expected_head):
    script=f"""set -eu
EXPECTED_SOURCE_COMMIT={shlex.quote(expected_head)}
ROOT=/opt/louksna
ENTRY="$ROOT/source-snapshot/missions/training-alta-resolucion-20261123/s3/runtime/louksna-agent/entrypoint.py"
python3 "$ROOT/installer/source_revision.py" "$ROOT/payload_assets/source/SOURCE_REVISION.json" "$ROOT/source-snapshot/SOURCE_REVISION.json" "$ROOT/CANONICAL_PAYLOAD_MANIFEST.json" >/var/log/c26-source-revision.log
python3 - "$ROOT/source-snapshot/SOURCE_REVISION.json" "$ROOT/CANONICAL_PAYLOAD_MANIFEST.json" "$EXPECTED_SOURCE_COMMIT" <<'PY'
import json,sys
revision=json.load(open(sys.argv[1])); manifest=json.load(open(sys.argv[2]))
assert revision.get("source_commit")==sys.argv[3]
assert manifest.get("source_commit")==sys.argv[3]
PY
test -x "$ROOT/venv/bin/python"
test -f "$ENTRY"
"$ROOT/venv/bin/python" "$ENTRY" --self-test >/var/log/c26-runtime-self-test.log 2>&1
python3 - /var/log/c26-runtime-self-test.log <<'LUNA'
import json,sys
result=json.load(open(sys.argv[1]))
if result.get("status")!="PASS" or result.get("agent")!="METAGENTE_LUNA" or result.get("identity")!="LUNA" or result.get("capability_count",0)<400:
    raise SystemExit("C26_METAGENTE_LUNA_SELF_TEST_INVALID:"+repr(result))
LUNA
"$ROOT/venv/bin/piper" --help >/var/log/c26-piper-self-test.log 2>&1
"$ROOT/bin/whisper-cli" --help >/var/log/c26-whisper-self-test.log 2>&1 || test -s /var/log/c26-whisper-self-test.log
printf '%s\\n' 'Esta es una prueba de voz en español para LOUKSNA.' | "$ROOT/venv/bin/piper" --model "$ROOT/models/es_ES-sharvard-medium.onnx" --output_file /var/log/c26-voice-e2e.wav >/var/log/c26-piper-voice-e2e.log 2>&1
test -s /var/log/c26-voice-e2e.wav
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 /var/log/c26-voice-e2e.wav >/var/log/c26-voice-duration.log
python3 - /var/log/c26-voice-duration.log <<'PY'
import sys
duration=float(open(sys.argv[1]).read().strip())
if duration<=0.5 or duration>30:
    raise SystemExit("C26_PIPER_AUDIO_DURATION_INVALID:"+str(duration))
PY
"$ROOT/bin/whisper-cli" -m "$ROOT/models/ggml-tiny.bin" -l es -f /var/log/c26-voice-e2e.wav -nt -np >/var/log/c26-whisper-voice-e2e.log 2>&1
test -s /var/log/c26-whisper-voice-e2e.log
grep -Eiq 'prueba|voz|LOUKSNA|español|espanol' /var/log/c26-whisper-voice-e2e.log
test -s /var/log/c26-runtime-self-test.log
test -s /var/log/c26-piper-self-test.log
test -s /var/log/c26-whisper-self-test.log
test -x /usr/bin/louksna-zona-directiva
test -x /usr/local/bin/louksna-zona-directiva
test -f /usr/share/applications/louksna-zona-directiva.desktop
test -f /etc/systemd/system/louksna-custoszv12.service
test -x /usr/bin/kitty
test -x /usr/local/bin/louksna-custosz-terminal
test -x /usr/local/bin/louksna-custosz-status
test -x /usr/local/libexec/louksna-custosz-observer
test -f /usr/share/applications/louksna-custosz-terminal.desktop
test -s /usr/share/louksna/kitty/custoszv12-c26.session
test "$(grep -c '^new_tab ' /usr/share/louksna/kitty/custoszv12-c26.session)" -eq 5
kitty --version >/var/log/c26-kitty-version.log 2>&1
visudo -cf /etc/sudoers.d/louksna-observer >/var/log/c26-observer-sudoers.log 2>&1
sudo -n -u custosz /usr/local/libexec/louksna-custosz-observer --summary >/var/log/c26-observer-self-test.json
python3 - /var/log/c26-observer-self-test.json <<'PY'
import json,sys
status=json.load(open(sys.argv[1])).get("status")
if status not in ("PASS","NOT_INITIALIZED"):
    raise SystemExit("C26_OBSERVER_STATUS_INVALID:"+str(status))
PY
PLASMA_PID="$(pgrep -u c26tester -x plasmashell | head -n 1)"
test -n "$PLASMA_PID"
ENVIRONMENT="$(tr '\\000' '\\n' < "/proc/$PLASMA_PID/environ")"
WAYLAND_DISPLAY="$(printf '%s\\n' "$ENVIRONMENT" | sed -n 's/^WAYLAND_DISPLAY=//p' | head -n 1)"
XDG_RUNTIME_DIR="$(printf '%s\\n' "$ENVIRONMENT" | sed -n 's/^XDG_RUNTIME_DIR=//p' | head -n 1)"
DBUS_SESSION_BUS_ADDRESS="$(printf '%s\\n' "$ENVIRONMENT" | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p' | head -n 1)"
test -n "$WAYLAND_DISPLAY" && test -n "$XDG_RUNTIME_DIR" && test -n "$DBUS_SESSION_BUS_ADDRESS"
systemd-analyze verify /etc/systemd/system/louksna-custoszv12.service >/var/log/c26-systemd-verify.log 2>&1
systemctl daemon-reload
systemctl show louksna-custoszv12.service -p LoadState --value | grep -qx loaded
echo C26_SYSTEMD_UNIT_LOAD_PASS
runuser -u c26tester -- env HOME=/home/c26tester WAYLAND_DISPLAY="$WAYLAND_DISPLAY" XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" DBUS_SESSION_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS" GDK_BACKEND=wayland /usr/local/bin/louksna-zona-directiva >/var/log/c26-gui-launch.log 2>&1 &
GUI_LAUNCHER=$!
sleep 10
GUI_PID="$(ps -u c26tester -o pid=,args= | grep -E '[l]ouksna-zona-directiva' | awk 'NR==1{{print $1}}')"
if [ -z "$GUI_PID" ]; then
  cat /var/log/c26-gui-launch.log
  kill "$GUI_LAUNCHER" 2>/dev/null || true
  exit 83
fi
kill "$GUI_PID" 2>/dev/null || true
kill "$GUI_LAUNCHER" 2>/dev/null || true
echo C26_GUI_WAYLAND_LAUNCH_PASS
sleep 2
runuser -u c26tester -- env HOME=/home/c26tester WAYLAND_DISPLAY="$WAYLAND_DISPLAY" XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" DBUS_SESSION_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS" /usr/local/bin/louksna-custosz-terminal --listen-on=unix:/tmp/c26-kitty.sock --override allow_remote_control=socket-only --config NONE >/var/log/c26-kitty-launch.log 2>&1 &
KITTY_LAUNCHER=$!
sleep 7
if ! pgrep -u c26tester -x kitty >/dev/null; then
  cat /var/log/c26-kitty-launch.log
  kill "$KITTY_LAUNCHER" 2>/dev/null || true
  exit 81
fi
runuser -u c26tester -- env HOME=/home/c26tester /usr/bin/kitty @ --to unix:/tmp/c26-kitty.sock ls >/var/log/c26-kitty-session.json
python3 - /var/log/c26-kitty-session.json <<'PY'
import json,sys
windows=json.load(open(sys.argv[1]))
tab_count=sum(len(os_window.get("tabs",[])) for os_window in windows)
if tab_count != 5:
    raise SystemExit("C26_KITTY_RUNTIME_TAB_COUNT:"+str(tab_count))
PY
pkill -TERM -u c26tester -x kitty || true
kill "$KITTY_LAUNCHER" 2>/dev/null || true
sleep 2
echo C26_RUNTIME_KITTY_SELF_TEST_PASS
"""
    qga_exec(client,script,timeout=300)
    hashes=qga_exec(client,"sha256sum /var/log/c26-source-revision.log /var/log/c26-runtime-self-test.log /var/log/c26-piper-self-test.log /var/log/c26-whisper-self-test.log /var/log/c26-voice-e2e.wav /var/log/c26-piper-voice-e2e.log /var/log/c26-whisper-voice-e2e.log /var/log/c26-gui-launch.log /var/log/c26-systemd-verify.log /var/log/c26-kitty-version.log /var/log/c26-observer-self-test.json /var/log/c26-kitty-session.json /usr/share/louksna/kitty/custoszv12-c26.session")
    revision_log_sha=qga_exec(client,"sha256sum /var/log/c26-source-revision.log").split()[0]
    return {"phase":phase,"runtime_entrypoint_self_test_pass":True,"source_revision_recheck_pass":True,
        "source_revision_check_log_sha256":revision_log_sha,"piper_cli_pass":True,"whisper_cli_pass":True,
        "voice_e2e_pass":True,"gui_launcher_pass":True,"gui_wayland_runtime_launch_pass":True,
        "systemd_unit_present":True,"systemd_unit_load_pass":True,"kitty_package_pass":True,"kitty_session_tabs":5,
        "kitty_observer_read_only_pass":True,"kitty_wayland_session_launch_pass":True,
        "self_test_hashes":hashes,"self_test_output_sha256":sha((hashes+"C26_RUNTIME_KITTY_SELF_TEST_PASS").encode())}


def guest_install_lifecycle(client,method,expected_head):
    token="C26-PRESERVE-"+expected_head
    setup=f"""set -eu
for d in /var/lib/custosz/c26-preservation /var/lib/louksna/c26-preservation /etc/louksna/c26-preservation; do mkdir -p "$d"; done
printf '%s' '{token}' > /var/lib/custosz/c26-preservation/c26.txt
printf '%s' '{token}' > /var/lib/louksna/c26-preservation/c26.txt
printf '%s' '{token}' > /etc/louksna/c26-preservation/c26.txt
"""
    qga_exec(client,setup,timeout=120)
    initial=guest_runtime_smoke(client,method,"initial",expected_head)
    if method=="deb":
        upgrade="""set -eu
RELEASE_VERSION="$(dpkg-deb -f /mnt/host/LOUKSNA.deb Version)"
rm -rf /var/tmp/c26-baseline-root /var/tmp/louksna-c26-baseline.deb
mkdir -p /var/tmp/c26-baseline-root
if dpkg-deb --raw-extract /mnt/host/LOUKSNA.deb /var/tmp/c26-baseline-root >/var/log/c26-baseline-extract.log 2>&1; then
  :
else
  rc=$?
  cat /var/log/c26-baseline-extract.log
  echo C26_BASELINE_EXTRACT_FAILED
  df -h / /var/tmp
  df -i / /var/tmp
  free -h
  exit "$rc"
fi
BASELINE_VERSION="$(printf '%s~c26baseline1' "$RELEASE_VERSION")"
sed -i "s/^Version:.*/Version: $BASELINE_VERSION/" /var/tmp/c26-baseline-root/DEBIAN/control
# The package's payload is already a gzip archive. Do not gzip that data again:
# Debian's default compression wastes guest CPU/RAM and can trigger pressure in the
# constrained 2 GiB VM without improving the already-compressed payload.
if dpkg-deb --build --root-owner-group -Znone /var/tmp/c26-baseline-root /var/tmp/louksna-c26-baseline.deb >/var/log/c26-baseline-build.log 2>&1; then
  :
else
  rc=$?
  cat /var/log/c26-baseline-build.log
  echo C26_BASELINE_BUILD_FAILED
  df -h / /var/tmp
  df -i / /var/tmp
  free -h
  exit "$rc"
fi
if dpkg --force-downgrade -i /var/tmp/louksna-c26-baseline.deb >/var/log/c26-baseline-install.log 2>&1; then
  :
else
  rc=$?
  cat /var/log/c26-baseline-install.log
  echo C26_BASELINE_INSTALL_FAILED
  df -h / /var/tmp
  df -i / /var/tmp
  free -h
  exit "$rc"
fi
test "$(dpkg-query -W -f='${Version}' louksna)" = "$BASELINE_VERSION"
if dpkg -i /mnt/host/LOUKSNA.deb >/var/log/c26-upgrade.log 2>&1; then
  :
else
  rc=$?
  cat /var/log/c26-upgrade.log
  echo C26_DEB_UPGRADE_FAILED
  dpkg --audit || true
  df -h / /var/tmp
  df -i / /var/tmp
  free -h
  exit "$rc"
fi
test "$(dpkg-query -W -f='${Version}' louksna)" = "$RELEASE_VERSION"
echo C26_DEB_UPGRADE_PASS
"""
        qga_exec(client,upgrade,timeout=3600)
        qga_exec(client,"dpkg -i /mnt/host/LOUKSNA.deb >/var/log/c26-reinstall.log 2>&1 && dpkg -s louksna | grep -qx 'Status: install ok installed' && echo C26_DEB_REINSTALL_PASS",timeout=3600)
    else:
        qga_exec(client,"/bin/sh /mnt/host/LOUKSNA.sh --update >/var/log/c26-update.log 2>&1 && echo C26_SHELL_UPDATE_PASS",timeout=3600)
        qga_exec(client,"/bin/sh /mnt/host/LOUKSNA.sh >/var/log/c26-reinstall.log 2>&1 && echo C26_SHELL_REINSTALL_PASS",timeout=3600)
    preserve_check=f"""set -eu
for f in /var/lib/custosz/c26-preservation/c26.txt /var/lib/louksna/c26-preservation/c26.txt /etc/louksna/c26-preservation/c26.txt; do test "$(cat "$f")" = '{token}'; done
sha256sum /var/lib/custosz/c26-preservation/c26.txt /var/lib/louksna/c26-preservation/c26.txt /etc/louksna/c26-preservation/c26.txt
echo C26_PRESERVATION_PASS
"""
    qga_exec(client,preserve_check,timeout=120)
    update_reinstall=guest_runtime_smoke(client,method,"after-update-reinstall",expected_head)
    if method=="deb":
        qga_exec(client,"dpkg -P louksna >/var/log/c26-uninstall.log 2>&1",timeout=900)
    else:
        qga_exec(client,"/bin/sh /mnt/host/LOUKSNA.sh --uninstall >/var/log/c26-uninstall.log 2>&1",timeout=900)
    uninstall_check=f"""set -eu
test ! -e /opt/louksna
test ! -e /usr/local/bin/louksna-zona-directiva
test ! -e /usr/local/bin/louksna-custosz-status
test ! -e /usr/local/bin/louksna-custosz-terminal
test ! -e /usr/local/libexec/louksna-custosz-observer
test ! -e /usr/share/applications/louksna-zona-directiva.desktop
test ! -e /usr/share/applications/louksna-custosz-terminal.desktop
test ! -e /usr/share/louksna/kitty/custoszv12-c26.session
test ! -e /etc/sudoers.d/louksna-observer
test ! -e /etc/systemd/system/louksna-custoszv12.service
for f in /var/lib/custosz/c26-preservation/c26.txt /var/lib/louksna/c26-preservation/c26.txt /etc/louksna/c26-preservation/c26.txt; do test "$(cat "$f")" = '{token}'; done
"""
    if method=="deb":
        uninstall_check+="if dpkg -s louksna >/dev/null 2>&1; then exit 82; fi"+chr(10)
    qga_exec(client,uninstall_check+"echo C26_UNINSTALL_AND_DATA_PRESERVATION_PASS",timeout=180)
    if method=="deb":
        qga_exec(client,"dpkg -i /mnt/host/LOUKSNA.deb >/var/log/c26-final-reinstall.log 2>&1",timeout=3600)
    else:
        qga_exec(client,"/bin/sh /mnt/host/LOUKSNA.sh >/var/log/c26-final-reinstall.log 2>&1",timeout=3600)
    final=guest_runtime_smoke(client,method,"final-reinstall",expected_head)
    preservation_final=qga_exec(client,preserve_check,timeout=120)
    if method=="deb":
        logs=qga_exec(client,"sha256sum /var/log/c26-upgrade.log /var/log/c26-reinstall.log /var/log/c26-uninstall.log /var/log/c26-final-reinstall.log")
    else:
        logs=qga_exec(client,"sha256sum /var/log/c26-update.log /var/log/c26-reinstall.log /var/log/c26-uninstall.log /var/log/c26-final-reinstall.log")
    lifecycle={"initial_runtime_self_test":initial,"update_pass":True,"reinstall_pass":True,
        "data_preservation_after_update_reinstall_pass":True,"uninstall_pass":True,
        "data_preservation_after_uninstall_pass":True,"final_reinstall_pass":True,
        "update_reinstall_runtime_self_test":update_reinstall,
        "final_runtime_self_test":final,"data_preservation_after_final_reinstall_pass":True,
        "lifecycle_logs_sha256":logs,"preservation_check_sha256":sha(preservation_final.encode())}
    lifecycle["all_lifecycle_gates_pass"]=all(lifecycle[k] for k in (
        "update_pass","reinstall_pass","data_preservation_after_update_reinstall_pass","uninstall_pass",
        "data_preservation_after_uninstall_pass","final_reinstall_pass","data_preservation_after_final_reinstall_pass"))
    if not lifecycle["all_lifecycle_gates_pass"]:raise RuntimeError("C26_INSTALL_LIFECYCLE_ACCEPTANCE_FAILED:"+method)
    return lifecycle


def install_on_clone(base,method,expected_head):
    artifact_path=DIST/("LOUKSNA.deb" if method=="deb" else "LOUKSNA.sh")
    installer_artifact_sha256=sha(artifact_path)
    name="c26-"+method
    overlay=create_overlay(base,name+".qcow2")
    vm_uuid=str(uuid.uuid4())
    proc,client,log,ga,serial=boot_vm(overlay,name,vm_uuid)
    try:
        qga_exec(client,f"hostnamectl set-hostname {name}; rm -f /etc/machine-id /var/lib/dbus/machine-id; systemd-machine-id-setup",timeout=120)
        machine_id=qga_exec(client,"cat /etc/machine-id").strip()
        qga_exec(client,"mkdir -p /mnt/host; mountpoint -q /mnt/host || mount -t 9p -o trans=virtio,version=9p2000.L hostshare /mnt/host; test -r /mnt/host/LOUKSNA.deb || { echo C26_DEB_ARTIFACT_NOT_VISIBLE; exit 44; }; test -r /mnt/host/LOUKSNA.sh || { echo C26_SHELL_ARTIFACT_NOT_VISIBLE; exit 45; }",timeout=120)
        configure_qemu_user_network(client)
        dependencies=shlex.join(deb_dependency_packages())
        dependency_cmd=f"""set -eu
DEBIAN_FRONTEND=noninteractive apt-get update >/var/log/c26-apt-update.log 2>&1 || {{ tail -n 120 /var/log/c26-apt-update.log; exit 51; }}
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends {dependencies} >/var/log/c26-dependencies.log 2>&1 || {{ tail -n 120 /var/log/c26-dependencies.log; exit 52; }}
"""
        qga_exec(client,dependency_cmd,timeout=1800)
        if method=="deb":
            install_cmd="""set -eu
if ! dpkg -i /mnt/host/LOUKSNA.deb >/var/log/c26-installer.log 2>&1; then
  if ! DEBIAN_FRONTEND=noninteractive apt-get -f install -y >>/var/log/c26-installer.log 2>&1; then
    tail -n 120 /var/log/c26-installer.log
    exit 61
  fi
  if ! dpkg --configure -a >>/var/log/c26-installer.log 2>&1; then
    tail -n 120 /var/log/c26-installer.log
    exit 62
  fi
fi
"""
        else:
            install_cmd="/bin/sh /mnt/host/LOUKSNA.sh >/var/log/c26-installer.log 2>&1 || { tail -n 120 /var/log/c26-installer.log; exit 63; }"
        qga_exec(client,install_cmd,timeout=3600)
        qga_exec(client,"test -x /opt/louksna/installer/install-runtime.sh && test -f /opt/louksna/source-snapshot/SOURCE_REVISION.json",timeout=120)
        revision_check=qga_exec(client,"python3 /opt/louksna/installer/source_revision.py /opt/louksna/payload_assets/source/SOURCE_REVISION.json /opt/louksna/source-snapshot/SOURCE_REVISION.json /opt/louksna/CANONICAL_PAYLOAD_MANIFEST.json",timeout=120)
        revision_receipt=json.loads(revision_check)
        if revision_receipt.get("status")!="PASS":raise RuntimeError("C26_SOURCE_REVISION_INSTALL_VALIDATION_FAILED")
        rev=revision_receipt["source_revision_sha256"]
        revision=json.loads(qga_exec(client,"cat /opt/louksna/source-snapshot/SOURCE_REVISION.json"))
        source_commit=revision.get("source_commit","")
        if source_commit!=expected_head:raise RuntimeError("C26_INSTALLED_SOURCE_COMMIT_MISMATCH:"+str(source_commit)+":EXPECTED:"+str(expected_head))
        qga_exec(client,"test -f /opt/louksna/source-snapshot/luna_core/manifest.json && test -f /opt/louksna/source-snapshot/luna_core/certification/METAGENTE_LUNA_CERTIFICATION.json",timeout=120)
        desktop=inspect_desktop(client)
        if desktop["display_protocol"]!="Wayland" or not desktop["native_wayland"]:
            qga_exec(client,"systemctl restart sddm || true; sleep 45",timeout=90)
            desktop=inspect_desktop(client)
        if desktop["version_id"]!="13" or desktop["desktop"]!="KDE Plasma" or not desktop["native_wayland"]:
            raise RuntimeError("C26_NATIVE_WAYLAND_VM_CHECK_FAILED:"+json.dumps(desktop,sort_keys=True))
        if desktop["no_swap"] is not True:raise RuntimeError("C26_GUEST_SWAP_PRESENT")
        lifecycle=guest_install_lifecycle(client,method,expected_head)
        desktop=inspect_desktop(client)
        if desktop["version_id"]!="13" or desktop["desktop"]!="KDE Plasma" or not desktop["native_wayland"] or not desktop["no_swap"]:
            raise RuntimeError("C26_FINAL_REINSTALL_DESKTOP_VALIDATION_FAILED:"+json.dumps(desktop,sort_keys=True))
        final_revision=json.loads(qga_exec(client,"cat /opt/louksna/source-snapshot/SOURCE_REVISION.json"))
        if final_revision.get("source_commit")!=expected_head:
            raise RuntimeError("C26_FINAL_REINSTALL_SOURCE_COMMIT_MISMATCH")
        if method=="deb":
            dpkg=qga_exec(client,"dpkg-query -s louksna 2>/dev/null | grep '^Status:'").strip()
            if dpkg!="Status: install ok installed":raise RuntimeError("C26_DEB_PACKAGE_NOT_REGISTERED:"+dpkg)
        return {"state":"PASS","target_os":"Debian GNU/Linux 13","desktop":"KDE Plasma","display_protocol":"Wayland",
            "native_wayland":True,"method":method,"machine_id":machine_id,"vm_uuid":vm_uuid,
            "installer_artifact_path":str(artifact_path),"installer_artifact_sha256":installer_artifact_sha256,
            "source_revision_sha256":rev,"source_commit":source_commit,"desktop_evidence":desktop,
            "installer_log":"/var/log/c26-installer.log","runtime_self_test":lifecycle["final_runtime_self_test"]["runtime_entrypoint_self_test_pass"],
            "kitty_integration_pass":lifecycle["final_runtime_self_test"]["kitty_wayland_session_launch_pass"],
            "lifecycle":lifecycle,"lifecycle_pass":lifecycle["all_lifecycle_gates_pass"]}
    finally:
        stop_vm(proc,client,log)

def validate_lifecycle_evidence(installs,expected_head,expected_artifact_hashes):
    required=("update_pass","reinstall_pass","uninstall_pass","final_reinstall_pass",
        "data_preservation_after_update_reinstall_pass","data_preservation_after_uninstall_pass",
        "data_preservation_after_final_reinstall_pass","all_lifecycle_gates_pass")
    summary={}
    for method in ("deb","shell"):
        result=installs.get(method)
        if not isinstance(result,dict) or result.get("state")!="PASS":
            raise RuntimeError("C26_INSTALL_METHOD_NOT_PASS:"+method)
        artifact_hash=result.get("installer_artifact_sha256","")
        if not isinstance(artifact_hash,str) or len(artifact_hash)!=64 or any(c not in "0123456789abcdef" for c in artifact_hash):
            raise RuntimeError("C26_INSTALLER_ARTIFACT_HASH_INVALID:"+method)
        if result.get("method")!=method or result.get("source_commit")!=expected_head:
            raise RuntimeError("C26_INSTALLER_METHOD_OR_SOURCE_BINDING_INVALID:"+method)
        if not isinstance(expected_artifact_hashes,dict) or artifact_hash!=expected_artifact_hashes.get(method):
            raise RuntimeError("C26_INSTALLER_ARTIFACT_HASH_BINDING_MISMATCH:"+method)
        lifecycle=result.get("lifecycle")
        if not isinstance(lifecycle,dict) or any(lifecycle.get(k) is not True for k in required):
            raise RuntimeError("C26_LIFECYCLE_EVIDENCE_INCOMPLETE:"+method)
        if not lifecycle.get("lifecycle_logs_sha256"):
            raise RuntimeError("C26_LIFECYCLE_LOG_HASHES_MISSING:"+method)
        preservation_sha=lifecycle.get("preservation_check_sha256","")
        if not isinstance(preservation_sha,str) or len(preservation_sha)!=64 or any(c not in "0123456789abcdef" for c in preservation_sha):
            raise RuntimeError("C26_PRESERVATION_RECEIPT_HASH_INVALID:"+method)
        lifecycle_log_hashes=lifecycle.get("lifecycle_logs_sha256","")
        log_digests=re.findall(r"(?m)^([0-9a-f]{64})\s",lifecycle_log_hashes)
        if len(log_digests)!=4:
            raise RuntimeError("C26_LIFECYCLE_LOG_DIGEST_INVENTORY_INVALID:"+method)
        for phase in ("initial_runtime_self_test","update_reinstall_runtime_self_test","final_runtime_self_test"):
            smoke=lifecycle.get(phase)
            if not isinstance(smoke,dict):
                raise RuntimeError("C26_RUNTIME_SMOKE_MISSING:"+method+":"+phase)
            for key in ("runtime_entrypoint_self_test_pass","source_revision_recheck_pass",
                        "piper_cli_pass","whisper_cli_pass","voice_e2e_pass","gui_launcher_pass",
                        "gui_wayland_runtime_launch_pass","systemd_unit_load_pass","kitty_package_pass",
                        "kitty_observer_read_only_pass","kitty_wayland_session_launch_pass"):
                if smoke.get(key) is not True:
                    raise RuntimeError("C26_RUNTIME_SMOKE_GATE_FAILED:"+method+":"+phase+":"+key)
            if smoke.get("kitty_session_tabs") != 5:
                raise RuntimeError("C26_KITTY_SESSION_TAB_COUNT_INVALID:"+method+":"+phase)
            for hash_field in ("self_test_output_sha256","source_revision_check_log_sha256"):
                digest=smoke.get(hash_field,"")
                if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
                    raise RuntimeError("C26_RUNTIME_SMOKE_HASH_INVALID:"+method+":"+phase+":"+hash_field)
        if result.get("runtime_self_test") is not True or result.get("kitty_integration_pass") is not True:
            raise RuntimeError("C26_FINAL_RUNTIME_OR_KITTY_NOT_PASS:"+method)
    return {
        "installation_lifecycle":{"deb":installs["deb"]["lifecycle"],"shell":installs["shell"]["lifecycle"]},
        "installer_artifact_sha256":{"deb":installs["deb"]["installer_artifact_sha256"],
            "shell":installs["shell"]["installer_artifact_sha256"]},
        "both_update_pass":True,
        "both_reinstall_pass":True,
        "both_uninstall_pass":True,
        "both_data_preservation_pass":True,
        "both_final_reinstall_pass":True,
        "both_runtime_self_tests_pass":True,
        "both_voice_e2e_pass":True,
        "both_gui_runtime_launch_pass":True,
        "both_systemd_service_load_pass":True,
        "both_kitty_wayland_launch_pass":True,
        "both_kitty_observer_read_only_pass":True,
        "both_gui_launcher_pass":True,
        "both_voice_cli_pass":True,
        "kitty_session_tab_count":5,
        "no_swap_after_final_reinstall":all(x.get("desktop_evidence",{}).get("no_swap") is True for x in installs.values()),
        "lifecycle_acceptance_pass":True
    }


def _termination_handler(signum,frame):
    raise RuntimeError("C26_EXECUTOR_TERMINATION_REQUESTED:"+str(signum))


def inspect_installer_payloads(build,expected_head):
    """Read both final installers and prove they embed the exact canonical payload."""
    expected_payload=build.get("payload_sha256")
    if not isinstance(expected_payload,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_payload):
        raise RuntimeError("C26_CANONICAL_PAYLOAD_SHA256_INVALID")
    deb_bytes=subprocess.check_output(["dpkg-deb","--fsys-tarfile",str(DIST/"LOUKSNA.deb")])
    with tarfile.open(fileobj=io.BytesIO(deb_bytes),mode="r:") as outer:
        member=next((m for m in outer.getmembers() if m.name.endswith("usr/share/louksna/payload.tar.gz")),None)
        if member is None:raise RuntimeError("C26_DEB_EMBEDDED_PAYLOAD_MISSING")
        stream=outer.extractfile(member)
        if stream is None:raise RuntimeError("C26_DEB_EMBEDDED_PAYLOAD_UNREADABLE")
        deb_payload=stream.read()
    deb_payload_sha=hashlib.sha256(deb_payload).hexdigest()
    if deb_payload_sha!=expected_payload:raise RuntimeError("C26_DEB_EMBEDDED_PAYLOAD_HASH_MISMATCH")
    shell_bytes=(DIST/"LOUKSNA.sh").read_bytes()
    marker=b"\n__LOUKSNA_PAYLOAD__\n"
    if shell_bytes.count(marker)!=1:raise RuntimeError("C26_SHELL_PAYLOAD_MARKER_INVALID")
    encoded=shell_bytes.split(marker,1)[1]
    try:shell_payload=base64.decodebytes(encoded)
    except Exception as exc:raise RuntimeError("C26_SHELL_PAYLOAD_BASE64_INVALID") from exc
    shell_payload_sha=hashlib.sha256(shell_payload).hexdigest()
    if shell_payload_sha!=expected_payload:raise RuntimeError("C26_SHELL_EMBEDDED_PAYLOAD_HASH_MISMATCH")
    if shell_payload!=deb_payload:raise RuntimeError("C26_INSTALLER_EMBEDDED_PAYLOADS_DIFFER")
    with tarfile.open(fileobj=io.BytesIO(deb_payload),mode="r:gz") as inner:
        names=inner.getnames()
        revision_name=next((n for n in names if n.endswith("payload_assets/source/SOURCE_REVISION.json")),None)
        manifest_name=next((n for n in names if n=="CANONICAL_PAYLOAD_MANIFEST.json"),None)
        if not revision_name or not manifest_name:raise RuntimeError("C26_EMBEDDED_SOURCE_IDENTITY_FILES_MISSING")
        revision_file=inner.extractfile(revision_name);manifest_file=inner.extractfile(manifest_name)
        if revision_file is None or manifest_file is None:raise RuntimeError("C26_EMBEDDED_SOURCE_IDENTITY_FILES_UNREADABLE")
        revision_bytes=revision_file.read();manifest_bytes=manifest_file.read()
    revision=json.loads(revision_bytes);manifest=json.loads(manifest_bytes)
    revision_sha=hashlib.sha256(revision_bytes).hexdigest()
    row=next((x for x in manifest.get("files",[]) if x.get("path")=="payload_assets/source/SOURCE_REVISION.json"),None)
    if revision.get("source_commit")!=expected_head or manifest.get("source_commit")!=expected_head:
        raise RuntimeError("C26_EMBEDDED_SOURCE_COMMIT_MISMATCH:"+str(revision.get("source_commit"))+":"+str(manifest.get("source_commit"))+":"+expected_head)
    if not row or row.get("sha256")!=revision_sha:
        raise RuntimeError("C26_EMBEDDED_SOURCE_REVISION_MANIFEST_HASH_MISMATCH")
    return {
        "deb_embedded_payload_sha256":deb_payload_sha,
        "shell_embedded_payload_sha256":shell_payload_sha,
        "payload_sha256":expected_payload,
        "source_revision_sha256":revision_sha,
        "source_commit":revision["source_commit"],
        "manifest_source_commit":manifest["source_commit"],
        "deb_shell_payload_byte_parity":True,
        "embedded_source_identity_pass":True
    }


def main():
    import signal
    signal.signal(signal.SIGTERM,_termination_handler)
    signal.signal(signal.SIGINT,_termination_handler)
    task=os.environ.get("CUSTOSZ_TASK_ID","");plan=os.environ.get("CUSTOSZ_PLAN_ID","");plan_sha=os.environ.get("CUSTOSZ_PLAN_SHA256","")
    if task and WORK.name!=task:raise RuntimeError("C26_TASK_WORKSPACE_BINDING_MISMATCH")
    branch=run(["git","-C",str(ROOT),"branch","--show-current"]).stdout.strip()
    head=run(["git","-C",str(ROOT),"rev-parse","HEAD"]).stdout.strip()
    WORK.mkdir(parents=True,exist_ok=True);BASE_WORK.mkdir(parents=True,exist_ok=True)
    EVIDENCE_ROOT.mkdir(parents=True,exist_ok=True);os.chmod(EVIDENCE_ROOT,0o755)
    report_path=REPORTS/"C26_INDEPENDENT_RELEASE_VALIDATION.json"
    report={"schema":"louksna.c26.independent-release-validation.v1","condition_id":"C26","task_id":task,
        "plan_id":plan,"plan_sha256":plan_sha,"branch":branch,"source_commit":head,"status":"BLOCKED",
        "deb_clean_vm_install_pass":False,"shell_clean_vm_install_pass":False,"both_debian13":False,
        "both_kde_plasma":False,"both_native_wayland":False,"functional_parity_pass":False,
        "independent_validation_pass":False,"functional_parity":False,"independent_environments":False,
        "clean_vm_installations":{"deb":{"state":"NOT_RUN"},"shell":{"state":"NOT_RUN"}},
        "task_workspace":str(WORK),"base_workspace":str(BASE_WORK),
        "task_workspace_scoped":bool(task and WORK.name==task),
        "executor_pid":os.getpid(),"executor_pgid":os.getpgrp()}
    try:
        if branch!="work/c05-v4-d15-control-repair-20261202":raise RuntimeError("C26_WRONG_BRANCH")
        from release_validator import IndependentReleaseValidator
        validator=IndependentReleaseValidator(deb_path=DIST/"LOUKSNA.deb",shell_path=DIST/"LOUKSNA.sh",
            manifest_path=DIST/"CANONICAL_PAYLOAD_MANIFEST.json")
        build=validator.inspect_build()
        embedded_payload=inspect_installer_payloads(build,head)
        virtual=validator.inspect_virtualization(ISO)
        if not build.get("common_payload_declared"):raise RuntimeError("C26_COMMON_PAYLOAD_NOT_DECLARED")
        if build.get("source_commit")!=head:raise RuntimeError("C26_INSTALLER_SOURCE_COMMIT_NOT_CURRENT:"+str(build.get("source_commit")))
        if not all(virtual.get(k) for k in ("qemu_available","qemu_img_available","debian13_install_media_available")):
            raise RuntimeError("C26_VIRTUALIZATION_PREFLIGHT_FAILED:"+json.dumps(virtual,sort_keys=True))
        if virtual.get("accelerator") not in {"kvm","tcg"}:
            raise RuntimeError("C26_QEMU_ACCELERATOR_NOT_SELECTED:"+json.dumps(virtual,sort_keys=True))
        report["embedded_payload_verification"]=embedded_payload
        report["virtualization"]={**virtual,"qemu_instance_accelerators":[]}
        pristine=install_base()
        base=create_overlay(pristine,"debian13-kde-configured.qcow2")
        base_uuid=str(uuid.uuid4())
        proc,client,log,ga,serial=boot_vm(base,"c26-base",base_uuid)
        try:
            os_release=qga_exec(client,"cat /etc/os-release")
            base_id,base_version=parse_os_release(os_release)
            base_os=f"{base_id} {base_version}"
            if base_os!="debian 13":raise RuntimeError("C26_BASE_OS_MISMATCH:"+base_os)
            if qga_exec(client,"swapon --show --noheadings").strip():raise RuntimeError("C26_BASE_VM_HAS_SWAP")
            ensure_kde_stack(client)
            base_desktop=inspect_desktop(client)
            if base_desktop["version_id"]!="13" or base_desktop["desktop"]!="KDE Plasma" or not base_desktop["native_wayland"] or not base_desktop["no_swap"]:
                raise RuntimeError("C26_BASE_KDE_WAYLAND_VALIDATION_FAILED:"+json.dumps(base_desktop,sort_keys=True))
        finally:
            stop_vm(proc,client,log)
        deb=install_on_clone(base,"deb",head)
        shell=install_on_clone(base,"shell",head)
        independent=bool(deb["machine_id"] and shell["machine_id"] and deb["machine_id"]!=shell["machine_id"] and deb["vm_uuid"]!=shell["vm_uuid"])
        lifecycle_summary=validate_lifecycle_evidence({"deb":deb,"shell":shell},head,
            {"deb":build["deb_sha256"],"shell":build["shell_sha256"]})
        no_swap_final=lifecycle_summary["no_swap_after_final_reinstall"]
        used_accelerators=list(QEMU_ACCELERATORS_USED)
        if not used_accelerators or any(x!=virtual["accelerator"] for x in used_accelerators):
            raise RuntimeError("C26_QEMU_ACCELERATOR_EXECUTION_BINDING_MISMATCH:"+json.dumps(used_accelerators))
        parity=bool(deb["source_revision_sha256"]==shell["source_revision_sha256"] and
            deb["source_commit"]==shell["source_commit"]==head and
            lifecycle_summary["lifecycle_acceptance_pass"] and lifecycle_summary["both_kitty_wayland_launch_pass"])
        report.update({"clean_vm_installations":{"deb":deb,"shell":shell},
            "base_desktop_evidence":base_desktop,"artifacts":build,**lifecycle_summary,
            "virtualization":{**virtual,"accelerator_used":virtual["accelerator"],
                "qemu_instance_accelerators":used_accelerators,
                "clean_vm_installations":{"deb":{"state":"PASS"},"shell":{"state":"PASS"}},
                "native_wayland_verified":True,"x11_substitution_used":False},
            "deb_clean_vm_install_pass":deb["state"]=="PASS","shell_clean_vm_install_pass":shell["state"]=="PASS",
            "both_debian13":deb["target_os"]==shell["target_os"]=="Debian GNU/Linux 13",
            "both_kde_plasma":deb["desktop"]==shell["desktop"]=="KDE Plasma",
            "both_native_wayland":deb["native_wayland"] is True and shell["native_wayland"] is True,
            "functional_parity_pass":parity,"functional_parity":parity,"independent_environments":independent,
            "independent_validation_pass":False,"evidence_dir":str(EVIDENCE_ROOT),
            "vm_base_disk":str(base),"pristine_vm_base_disk":str(pristine),
            "pristine_vm_base_sha256":sha(pristine),"iso_sha256":sha(ISO)})
        decision=validator.validate_report(report)
        if decision.get("status")!="PASS":raise RuntimeError("C26_RELEASE_VALIDATOR_BLOCKED:"+json.dumps(decision,sort_keys=True))
        required=("deb_clean_vm_install_pass","shell_clean_vm_install_pass","both_debian13","both_kde_plasma",
            "both_native_wayland","lifecycle_acceptance_pass","both_update_pass","both_reinstall_pass",
            "both_uninstall_pass","both_data_preservation_pass","both_final_reinstall_pass",
            "both_runtime_self_tests_pass","both_voice_e2e_pass","both_gui_runtime_launch_pass",
            "both_systemd_service_load_pass","both_kitty_wayland_launch_pass","both_kitty_observer_read_only_pass",
            "both_gui_launcher_pass","both_voice_cli_pass","no_swap_after_final_reinstall","functional_parity_pass")
        if not all(report.get(k) is True for k in required) or report.get("kitty_session_tab_count")!=5 or not independent:
            raise RuntimeError("C26_ACCEPTANCE_INVARIANTS_FAILED:"+json.dumps({k:report.get(k) for k in required},sort_keys=True))
        report["independent_validation_pass"]=True;report["status"]="PASS"
        report["release_validator_decision"]=decision
        write_json(EVIDENCE_ROOT/"C26_VM_EVIDENCE.json",report);write_json(report_path,report)
        print("C26_PASS")
        return 0
    except Exception as exc:
        report["status"]="BLOCKED";report["failure"]=str(exc);report["evidence_dir"]=str(EVIDENCE_ROOT)
        try:write_json(EVIDENCE_ROOT/"C26_VM_EVIDENCE.json",report);write_json(report_path,report)
        except Exception:pass
        print("C26_BLOCKED:"+str(exc),file=sys.stderr)
        return 1

if __name__=="__main__":sys.exit(main())
