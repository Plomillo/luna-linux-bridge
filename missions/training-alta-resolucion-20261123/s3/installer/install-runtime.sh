#!/bin/sh
set -eu
ROOT=/opt/louksna
ASSETS="$ROOT/payload_assets"
SOURCE="$ROOT/source-snapshot"
BRANCH=work/c05-v4-d15-control-repair-20261202
ARCH=$(dpkg --print-architecture)
[ "$ARCH" = amd64 ] || { echo "LOUKSNA requiere amd64; detectado $ARCH" >&2; exit 21; }
. /etc/os-release
[ "${ID:-}" = debian ] && [ "${VERSION_ID:-}" = 13 ] || { echo "LOUKSNA requiere Debian GNU/Linux 13" >&2; exit 22; }
command -v apt-get >/dev/null
INSTALL_OS_PACKAGES=1
if [ "${1:-}" = "--dpkg-postinst" ]; then
  INSTALL_OS_PACKAGES=0
elif [ "${1:-}" != "" ]; then
  echo "LOUKSNA_INSTALL_RUNTIME_INVALID_OPTION:$1" >&2
  exit 26
fi
if [ "$INSTALL_OS_PACKAGES" -eq 1 ]; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates curl git python3 python3-venv python3-pip systemd sudo \
    libwebkit2gtk-4.1-0 libgtk-3-0t64 libayatana-appindicator3-1 librsvg2-2 \
    libasound2t64 alsa-utils ffmpeg libopenblas0 libgomp1 libstdc++6 \
    dbus-user-session pipewire wireplumber xwayland desktop-file-utils gstreamer1.0-plugins-base gstreamer1.0-plugins-good kitty sqlite3
fi
getent group louksna >/dev/null || groupadd --system louksna
getent passwd louksna >/dev/null || useradd --system --create-home --home-dir /var/lib/louksna --shell /usr/sbin/nologin --gid louksna louksna
getent group custosz >/dev/null || groupadd --system custosz
getent passwd custosz >/dev/null || useradd --system --create-home --home-dir /var/lib/custosz --shell /usr/sbin/nologin --gid custosz custosz
getent group custosz-validator >/dev/null || groupadd --system custosz-validator
getent passwd custosz-validator >/dev/null || useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin --gid custosz-validator custosz-validator
usermod -a -G custosz custosz-validator
usermod -a -G audio,input,render,video louksna || true
usermod -a -G audio,input custosz || true
mkdir -p "$ROOT" /var/lib/custosz/{reports,evidence,receipts,models,checkpoints} /etc/louksna/validator/public /etc/louksna/validator/private /etc/louksna
[ -f "$ASSETS/source/louksna-source-snapshot.tar.gz" ] || { echo 'SOURCE_SNAPSHOT_MISSING' >&2; exit 23; }
EXPECTED=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["source_commit"])' "$ROOT/CANONICAL_PAYLOAD_MANIFEST.json")
REVISION=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["source_commit"])' "$ASSETS/source/SOURCE_REVISION.json")
[ "$REVISION" = "$EXPECTED" ] || { echo 'SOURCE_SNAPSHOT_REVISION_MISMATCH' >&2; exit 24; }
rm -rf "$SOURCE"; mkdir -p "$SOURCE"
tar -xzf "$ASSETS/source/louksna-source-snapshot.tar.gz" -C "$ROOT"
install -m 0644 "$ASSETS/source/SOURCE_REVISION.json" "$SOURCE/SOURCE_REVISION.json"
python3 "$ROOT/installer/source_revision.py" \
  "$ASSETS/source/SOURCE_REVISION.json" "$SOURCE/SOURCE_REVISION.json" \
  "$ROOT/CANONICAL_PAYLOAD_MANIFEST.json"
[ -x "$ROOT/installer/install-runtime.sh" ] || { echo 'INSTALLED_RUNTIME_INSTALLER_NOT_EXECUTABLE' >&2; exit 27; }
[ -f "$SOURCE/missions/training-alta-resolucion-20261123/s3/runtime/louksna-agent/entrypoint.py" ] || { echo 'SOURCE_SNAPSHOT_ENTRYPOINT_MISSING' >&2; exit 25; }
[ -f "$SOURCE/luna_core/manifest.json" ] || { echo 'METAGENTE_LUNA_CORE_MANIFEST_MISSING' >&2; exit 28; }
[ -f "$SOURCE/luna_core/certification/METAGENTE_LUNA_CERTIFICATION.json" ] || { echo 'METAGENTE_LUNA_CERTIFICATION_MISSING' >&2; exit 29; }
python3 - "$ROOT" <<'VERIFY'
import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]); manifest=json.loads((root/"CANONICAL_PAYLOAD_MANIFEST.json").read_text())
for row in manifest["files"]:
 p=root/row["path"]
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=row["sha256"]:
  raise SystemExit("INSTALLED_PAYLOAD_FILE_HASH_MISMATCH:"+row["path"])
VERIFY
cp "$ASSETS/voice/es_ES-sharvard-medium.onnx" "$ROOT/models/" 2>/dev/null || { mkdir -p "$ROOT/models"; cp "$ASSETS/voice/es_ES-sharvard-medium.onnx" "$ROOT/models/"; }
cp "$ASSETS/voice/es_ES-sharvard-medium.onnx.json" "$ROOT/models/"
cp "$ASSETS/voice/ggml-tiny.bin" "$ROOT/models/"
cp "$ASSETS/voice/ggml-silero-v5.1.2.bin" "$ROOT/models/"
mkdir -p "$ROOT/bin" "$ROOT/lib/whisper"
install -m 0755 "$ASSETS/voice/whisper-cli" "$ROOT/bin/whisper-cli"
install -m 0644 "$ASSETS/voice/lib/"*.so* "$ROOT/lib/whisper/"
printf '%s\n' "$ROOT/lib/whisper" > /etc/ld.so.conf.d/louksna-whisper.conf
ldconfig
python3 -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install --no-cache-dir --upgrade pip
"$ROOT/venv/bin/pip" install --no-cache-dir -r "$ROOT/installer/requirements-runtime.txt"
"$ROOT/venv/bin/python" "$SOURCE/missions/training-alta-resolucion-20261123/s3/runtime/louksna-agent/entrypoint.py" --self-test >/var/log/louksna-metagente-luna-self-test.json
"$ROOT/venv/bin/python" - /var/log/louksna-metagente-luna-self-test.json <<'LUNA'
import json,sys
result=json.load(open(sys.argv[1]))
if result.get("status")!="PASS" or result.get("agent")!="METAGENTE_LUNA" or result.get("identity")!="LUNA" or result.get("capability_count",0)<400:
    raise SystemExit("METAGENTE_LUNA_SELF_TEST_INVALID:"+repr(result))
LUNA
install -m 0644 "$ASSETS/gui/louksna-zona-directiva_0.3.0_amd64.deb" /var/tmp/louksna-zona-directiva.deb
dpkg-deb -x /var/tmp/louksna-zona-directiva.deb /
rm -f /var/tmp/louksna-zona-directiva.deb
rm -f "/usr/share/applications/LOUKSNA ZONA DIRECTIVA.desktop"
cat > /usr/local/bin/louksna-zona-directiva <<'WRAPPER'
#!/bin/sh
set -eu
export LOUKSNA_ROOT=/opt/louksna
export LOUKSNA_REPO_ROOT=/opt/louksna/source-snapshot
export LOUKSNA_MODEL_DIR=/opt/louksna/models
export CUSTOSZ_REPO_ROOT=/opt/louksna/source
export PATH=/opt/louksna/venv/bin:/opt/louksna/bin:$PATH
export LD_LIBRARY_PATH=/opt/louksna/lib/whisper${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
exec /usr/bin/louksna-zona-directiva "$@"
WRAPPER
chmod 755 /usr/local/bin/louksna-zona-directiva
mkdir -p /usr/share/icons/hicolor/256x256/apps
ICON=$(find "$SOURCE/missions/training-alta-resolucion-20261123/s3/gui/src-tauri/icons" -maxdepth 1 -type f \( -name '128x128.png' -o -name 'icon.png' \) | head -1)
[ -z "$ICON" ] || install -m 0644 "$ICON" /usr/share/icons/hicolor/256x256/apps/louksna-zona-directiva.png
cat > /usr/share/applications/louksna-zona-directiva.desktop <<'DESKTOP'
[Desktop Entry]
Name=LOUKSNA Zona Directiva
Comment=METAGENTE LUNA · runtime certificado
Exec=/usr/local/bin/louksna-zona-directiva
Icon=/usr/share/icons/hicolor/256x256/apps/louksna-zona-directiva.png
Terminal=false
Type=Application
Categories=Utility;Development;
StartupNotify=true
DESKTOP
install -d -m 0755 /usr/share/louksna/kitty /usr/local/libexec
install -m 0644 "$SOURCE/missions/training-alta-resolucion-20261123/s3/runtime/custoszv12/kitty/custoszv12-c26.session" /usr/share/louksna/kitty/custoszv12-c26.session
install -m 0755 "$SOURCE/missions/training-alta-resolucion-20261123/s3/runtime/custoszv12/kitty/observer.py" /usr/local/libexec/louksna-custosz-observer
cat > /usr/local/bin/louksna-custosz-status <<'STATUS'
#!/bin/sh
set -eu
exec sudo -n -u custosz /usr/local/libexec/louksna-custosz-observer "$@"
STATUS
chmod 0755 /usr/local/bin/louksna-custosz-status
cat > /usr/local/bin/louksna-custosz-terminal <<'TERMINAL'
#!/bin/sh
set -eu
exec /usr/bin/kitty --session /usr/share/louksna/kitty/custoszv12-c26.session "$@"
TERMINAL
chmod 0755 /usr/local/bin/louksna-custosz-terminal
cat > /etc/sudoers.d/louksna-observer <<'SUDOERS'
ALL ALL=(custosz) NOPASSWD: /usr/local/libexec/louksna-custosz-observer
SUDOERS
chmod 0440 /etc/sudoers.d/louksna-observer
visudo -cf /etc/sudoers.d/louksna-observer
cat > /usr/share/applications/louksna-custosz-terminal.desktop <<'KITTYDESKTOP'
[Desktop Entry]
Name=LOUKSNA CUSTOSZ V12 Console
Comment=Consola de observación read-only de CUSTOSZ V12
Exec=/usr/local/bin/louksna-custosz-terminal
Icon=utilities-terminal
Terminal=false
Type=Application
Categories=System;TerminalEmulator;
StartupNotify=true
KITTYDESKTOP
if [ -f "$SOURCE/luna_core/certification/CUSTOSZ_V12_C10_VALIDATOR_V1.pem" ]; then
  install -m 0644 "$SOURCE/luna_core/certification/CUSTOSZ_V12_C10_VALIDATOR_V1.pem" /etc/louksna/validator/public/
fi
if [ -d /etc/custosz-validator/public ]; then
  find /etc/custosz-validator/public -maxdepth 1 -type f -name 'C*.pem' -exec install -m 0644 {} /etc/louksna/validator/public/ \;
fi
# Private validator keys are never packaged. Reuse only keys already provisioned on this host.
if [ -d /var/lib/custosz-validator/private ]; then
  find /var/lib/custosz-validator/private -maxdepth 1 -type f -name 'C*.pem' -exec install -m 0640 -o root -g custosz-validator {} /etc/louksna/validator/private/ \;
fi
chown root:custosz-validator /etc/louksna/validator/private
chmod 0750 /etc/louksna/validator/private
install -m 0644 "$ROOT/installer/louksna-custoszv12.service" /etc/systemd/system/louksna-custoszv12.service
install -m 0640 "$ROOT/installer/custosz.env.example" /etc/louksna/custosz.env.example
cat > /etc/louksna/louksna.env <<'ENV'
LOUKSNA_ROOT=/opt/louksna
LOUKSNA_REPO_ROOT=/opt/louksna/source-snapshot
LOUKSNA_MODEL_DIR=/opt/louksna/models
CUSTOSZ_REPO_ROOT=/opt/louksna/source
CUSTOSZV12_PYZ=/opt/louksna/payload_assets/custosz/CUSTOSZV12.pyz
CUSTOSZ_DB=/var/lib/custosz/custoszv12.sqlite3
CUSTOSZ_REPORT_DIR=/var/lib/custosz/reports
CUSTOSZ_CONDITION_REPORTS_DIR=/var/lib/custosz/reports
CUSTOSZ_EVIDENCE_ROOT=/var/lib/custosz/evidence
CUSTOSZ_RECEIPT_DIR=/var/lib/custosz/receipts
CUSTOSZ_VALIDATOR_PUBLIC_DIR=/etc/louksna/validator/public
CUSTOSZ_VALIDATOR_PRIVATE_DIR=/etc/louksna/validator/private
CUSTOSZ_OWNER_ID=custoszv12-worker@LOUKSNA
CUSTOSZ_LEASE_SECONDS=120
CUSTOSZ_SOURCE_BRANCH=work/c05-v4-d15-control-repair-20261202
ENV
chown -R custosz:custosz "$SOURCE" /var/lib/custosz
chown -R louksna:louksna /var/lib/louksna "$ROOT/models"
chmod 0750 /var/lib/custosz /var/lib/louksna
chmod 0640 /etc/louksna/louksna.env /etc/louksna/custosz.env.example
systemctl daemon-reload
update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
# The worker remains disabled until the operator supplies a real GitHub App ID, private key and webhook secret.
"$ROOT/venv/bin/python" "$SOURCE/missions/training-alta-resolucion-20261123/s3/runtime/louksna-agent/entrypoint.py" --self-test > /var/log/louksna-runtime-self-test.log 2>&1
"$ROOT/venv/bin/piper" --help > /var/log/louksna-piper-self-test.log 2>&1
"$ROOT/bin/whisper-cli" --help > /var/log/louksna-whisper-self-test.log 2>&1 || { test -s /var/log/louksna-whisper-self-test.log; }
kitty --version > /var/log/louksna-kitty-version.log 2>&1
test -x /usr/local/bin/louksna-custosz-status
test -x /usr/local/bin/louksna-custosz-terminal
test -s /usr/share/louksna/kitty/custoszv12-c26.session
test -f /usr/share/applications/louksna-custosz-terminal.desktop
test -s /var/log/louksna-runtime-self-test.log
/usr/local/bin/louksna-custosz-status --summary > /var/log/louksna-v12-observer-self-test.json
grep -Eq '"status": "(PASS|NOT_INITIALIZED)"' /var/log/louksna-v12-observer-self-test.json
echo 'LOUKSNA_INSTALL_RUNTIME_PASS'
