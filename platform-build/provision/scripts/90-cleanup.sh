#!/usr/bin/env bash
# Shrink and generalise a Packer image before export.
# On image first boot (RIPPLE_FIRSTBOOT=1) only the light cleanup runs: the
# machine is already unique, and zeroing would just wear the SD card / SSD.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

echo "==> [90] Cleanup"

apt_get -y autoremove --purge
apt_get -y clean
rm -rf /tmp/wp-cli-cache

if [[ "$RIPPLE_FIRSTBOOT" == 1 ]]; then
  echo "==> Provisioning complete"
  exit 0
fi

rm -rf /var/lib/apt/lists/* /tmp/ripple-config /tmp/ripple-files

# Let cloud-init run again on each imported copy
if command -v cloud-init >/dev/null; then cloud-init clean --logs || true; fi

# Fresh machine-id on first boot of each imported copy
truncate -s 0 /etc/machine-id
rm -f /var/lib/dbus/machine-id
ln -s /etc/machine-id /var/lib/dbus/machine-id

# Logs and shell history
find /var/log -type f -name '*.gz' -delete
find /var/log -type f -exec truncate -s 0 {} \;
rm -f /root/.bash_history /home/*/.bash_history

# Zero free space so the OVA compresses well
dd if=/dev/zero of=/EMPTY bs=1M status=none || true
rm -f /EMPTY
sync
echo "==> Build complete"
