#!/bin/bash
set -e
umask 022
VERSION="1.1.1"
DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD="$DIR/build-deb"
rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN"
mkdir -p "$BUILD/usr/bin"
mkdir -p "$BUILD/usr/lib/psych-ward"
mkdir -p "$BUILD/usr/share/applications"
mkdir -p "$BUILD/usr/share/polkit-1/actions"
mkdir -p "$BUILD/lib/systemd/system"

# Control
cat > "$BUILD/DEBIAN/control" << CONTROL
Package: psych-ward
Version: $VERSION
Section: net
Priority: optional
Architecture: amd64
Depends: tor (>= 0.4.0),
         python3 (>= 3.11),
         python3-venv,
         policykit-1,
         iptables,
         dnscrypt-proxy
Maintainer: Psych Ward Team
Description: Privacy suite — Tor proxy + DNS monitor
 Psych Ward combines Tor and DNSCrypt to provide anonymous
 browsing, DNS monitoring, and a firewall kill switch.
 .
 Features:
  * Tor proxy and IPv6 leak protection
  * Real-time DNS query monitor
  * Tor circuit viewer
  * Firewall with kill switch
  * System tray integration
CONTROL

# postinst
cat > "$BUILD/DEBIAN/postinst" << 'POSTINST'
#!/bin/bash
set -e
PATH='/usr/sbin:/usr/bin:/sbin:/bin'
INSTALL_DIR="/usr/lib/psych-ward"
VENV_DIR="$INSTALL_DIR/venv"
cd "$INSTALL_DIR/wheels"
sha256sum --check SHA256SUMS
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --require-hashes --no-index --find-links "$INSTALL_DIR/wheels" --requirement "$INSTALL_DIR/build-requirements.txt" --quiet
"$VENV_DIR/bin/pip" install --require-hashes --no-index --no-build-isolation --no-binary stem --find-links "$INSTALL_DIR/wheels" --requirement "$INSTALL_DIR/requirements.txt" --quiet
if ! getent passwd psychward >/dev/null; then
  useradd --system --home-dir /var/lib/psych-ward --shell /usr/sbin/nologin --user-group psychward
fi
install -d -o psychward -g psychward -m 0700 /var/lib/psych-ward/tor /var/lib/psych-ward/dnscrypt
systemctl daemon-reload
POSTINST

# prerm
cat > "$BUILD/DEBIAN/prerm" << 'PRERM'
#!/bin/bash
set -e
PATH='/usr/sbin:/usr/bin:/sbin:/bin'
/usr/lib/psych-ward/scripts/psych-ward-firewall.sh remove 2>/dev/null || true
systemctl stop psych-ward-dnscrypt.service psych-ward-tor.service 2>/dev/null || true
[ -d "/usr/lib/psych-ward/venv" ] && rm -rf "/usr/lib/psych-ward/venv"
exit 0
PRERM

# postrm
cat > "$BUILD/DEBIAN/postrm" << 'POSTRM'
#!/bin/bash
set -e
PATH='/usr/sbin:/usr/bin:/sbin:/bin'
if [ "${1:-}" = purge ]; then
  userdel psychward 2>/dev/null || true
  groupdel psychward 2>/dev/null || true
  rm -rf /var/lib/psych-ward
fi
systemctl daemon-reload 2>/dev/null || true
POSTRM

chmod 755 "$BUILD/DEBIAN/postinst" "$BUILD/DEBIAN/prerm" "$BUILD/DEBIAN/postrm"

# Binary wrapper
cat > "$BUILD/usr/bin/psych-ward" << 'BIN'
#!/bin/bash
export PYTHONPATH="/usr/lib/psych-ward"
cd /usr/lib/psych-ward
exec /usr/lib/psych-ward/venv/bin/python3 -m src.main "$@"
BIN
chmod 755 "$BUILD/usr/bin/psych-ward"

# Copy project files
cp -r "$DIR/src" "$BUILD/usr/lib/psych-ward/"
cp -r "$DIR/scripts" "$BUILD/usr/lib/psych-ward/"
cp "$DIR/requirements.txt" "$BUILD/usr/lib/psych-ward/"
cp "$DIR/build-requirements.txt" "$BUILD/usr/lib/psych-ward/"
python3 -m pip download --require-hashes --dest "$BUILD/usr/lib/psych-ward/wheels" --requirement "$DIR/requirements.txt" --requirement "$DIR/build-requirements.txt"
(cd "$BUILD/usr/lib/psych-ward/wheels" && sha256sum -- * > SHA256SUMS)
mkdir -p "$BUILD/usr/lib/psych-ward/config"
cp "$DIR/config/torrc" "$DIR/config/dnscrypt-proxy.toml" "$BUILD/usr/lib/psych-ward/config/"
mkdir -p "$BUILD/usr/lib/psych-ward/assets/fonts"
cp "$DIR/assets/fonts/"*.ttf "$BUILD/usr/lib/psych-ward/assets/fonts/"
# The app loads these at runtime for the window and tray icon.
mkdir -p "$BUILD/usr/lib/psych-ward/assets/icons"
cp "$DIR/assets/icons/psych-ward-"*.png "$BUILD/usr/lib/psych-ward/assets/icons/"
cp "$DIR/systemd/psych-ward-tor.service" "$DIR/systemd/psych-ward-dnscrypt.service" "$BUILD/lib/systemd/system/"
chmod 755 "$BUILD/usr/lib/psych-ward/scripts/"*.sh
find "$BUILD/usr/lib/psych-ward" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

# Desktop file
cat > "$BUILD/usr/share/applications/psych-ward.desktop" << 'DESKTOP'
[Desktop Entry]
Name=Psych Ward
Comment=Privacy suite — Tor transparent proxy + DNS monitor
Exec=psych-ward
Icon=psych-ward
Terminal=false
Type=Application
Categories=Network;Security;
StartupNotify=true
DESKTOP

# Icon (raster set installed under hicolor)
for size in 16 22 24 32 48 64 128 256 512; do
  mkdir -p "$BUILD/usr/share/icons/hicolor/${size}x${size}/apps"
  cp "$DIR/assets/icons/psych-ward-${size}.png" \
     "$BUILD/usr/share/icons/hicolor/${size}x${size}/apps/psych-ward.png"
done

# Polkit policy
cat > "$BUILD/usr/share/polkit-1/actions/me.psychward.firewall.policy" << 'POLKIT'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
 "http://www.freedesktop.org/software/polkit/policyconfig-1.dtd">
<policyconfig>
  <vendor>Psych Ward</vendor>
  <action id="me.psychward.firewall">
    <description>Manage Psych Ward firewall rules</description>
    <message>Authentication is required to modify firewall rules for Psych Ward</message>
    <defaults>
      <allow_any>auth_admin</allow_any>
      <allow_inactive>auth_admin</allow_inactive>
      <allow_active>auth_admin_keep</allow_active>
    </defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/lib/psych-ward/scripts/psych-ward-firewall.sh</annotate>
    <annotate key="org.freedesktop.policykit.exec.allow_gui">true</annotate>
  </action>
</policyconfig>
POLKIT

cat > "$BUILD/usr/share/polkit-1/actions/me.psychward.service.policy" << 'POLKIT'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
 "http://www.freedesktop.org/software/polkit/policyconfig-1.dtd">
<policyconfig>
  <vendor>Psych Ward</vendor>
  <action id="me.psychward.service">
    <description>Manage Psych Ward privacy services</description>
    <message>Authentication is required to manage Psych Ward privacy services</message>
    <defaults>
      <allow_any>auth_admin</allow_any>
      <allow_inactive>auth_admin</allow_inactive>
      <allow_active>auth_admin_keep</allow_active>
    </defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/lib/psych-ward/scripts/psych-ward-service.sh</annotate>
    <annotate key="org.freedesktop.policykit.exec.allow_gui">true</annotate>
  </action>
</policyconfig>
POLKIT

# Build
dpkg-deb --root-owner-group --build "$BUILD" "$DIR/psych-ward_${VERSION}_amd64.deb"
echo "Created: $DIR/psych-ward_${VERSION}_amd64.deb"
