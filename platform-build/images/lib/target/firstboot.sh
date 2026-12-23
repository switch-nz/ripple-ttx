#!/usr/bin/env bash
# Provision RIPPLE from the local payload on first boot. No network needed.
# Re-run by hand (e.g. after a failure) with:
#   sudo rm -f /var/lib/ripple/.provisioned && sudo systemctl restart ripple-firstboot
set -euo pipefail

SRC=/opt/ripple-installer
LOG=/var/log/ripple-firstboot.log
exec > >(tee -a "$LOG") 2>&1
echo "=== RIPPLE first-boot provisioning — $(cat "$SRC/VERSION") — $(date -u +%FT%TZ)"

# Let cloud-init finish first (user creation, hostname, rootfs resize on the Pi)
if command -v cloud-init >/dev/null; then
  echo "    waiting for cloud-init"
  timeout 900 cloud-init status --wait >/dev/null 2>&1 || true
fi

set -a
# shellcheck disable=SC1091
source "$SRC/build.env"
set +a
export RIPPLE_CONFIG_DIR="$SRC/provision/config"
export RIPPLE_FILES_DIR="$SRC/provision/files"
export RIPPLE_OFFLINE=1 RIPPLE_FIRSTBOOT=1

# Before anything else: until this runs, anyone who knows the published password can sign in
if [[ "${RIPPLE_NEW_PASSWORD:-0}" == 1 ]]; then
  bash "$RIPPLE_CONFIG_DIR/bin/ripple-first-password" "$RIPPLE_USER"
fi

echo "deb [trusted=yes] file:$SRC/repo ./" > /etc/apt/sources.list.d/ripple-local.list
install -d /opt/ripple/cache
for f in "$SRC"/cache/*; do
  [[ -e "/opt/ripple/cache/$(basename "$f")" ]] || cp "$f" /opt/ripple/cache/
done

for s in "$SRC"/provision/scripts/[0-9][0-9]-*.sh; do
  bash "$s"
done

install -d /var/lib/ripple
touch /var/lib/ripple/.provisioned
systemctl disable ripple-firstboot.service >/dev/null 2>&1 || true

ip_addr="$(hostname -I 2>/dev/null | awk '{print $1}')"
cat <<EOF

=== RIPPLE is ready ($(cat "$SRC/VERSION"))
    IP address : ${ip_addr:-none yet}
    Set it up  : http://${ip_addr:-<IP address>}/control/  (the password is on this screen)
    Hosts line : sudo ripple-hosts
    Log        : $LOG
    Passwords  : sign in, then  sudo cat /root/ripple/credentials.txt
EOF
# Show the sign-in details again, unless someone is using the screen
who | grep -q tty1 || systemctl restart getty@tty1.service 2>/dev/null || true
