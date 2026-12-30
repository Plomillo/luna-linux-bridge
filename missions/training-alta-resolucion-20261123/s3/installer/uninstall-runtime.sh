#!/bin/sh
set -eu
# Stop the optional worker and remove only product-owned runtime integration.
systemctl disable --now louksna-custoszv12.service 2>/dev/null || true
rm -f /etc/systemd/system/louksna-custoszv12.service
rm -f /usr/local/bin/louksna-zona-directiva
rm -f /usr/local/bin/louksna-custosz-status /usr/local/bin/louksna-custosz-terminal
rm -f /usr/local/libexec/louksna-custosz-observer
rm -f /usr/share/applications/louksna-zona-directiva.desktop
rm -f /usr/share/applications/louksna-custosz-terminal.desktop
rm -f /usr/share/icons/hicolor/256x256/apps/louksna-zona-directiva.png
rm -f /etc/ld.so.conf.d/louksna-whisper.conf
rm -f /etc/sudoers.d/louksna-validator /etc/sudoers.d/louksna-observer
rm -rf '/usr/lib/LOUKSNA ZONA DIRECTIVA'
rm -f /usr/bin/louksna-zona-directiva
rm -rf /usr/share/louksna/kitty
rmdir /usr/share/louksna 2>/dev/null || true
systemctl daemon-reload
ldconfig
update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
# /var/lib/custosz, /var/lib/louksna and /etc/louksna are user/application state and are preserved.
