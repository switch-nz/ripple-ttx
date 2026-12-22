#!/usr/bin/env bash
# ufw: allow only what the platform serves. SSH is opened first, so enabling
# the firewall never cuts off the session you're working in.
# CTFd is bound to 127.0.0.1 (Docker-published ports would bypass ufw).
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

if [[ "${RIPPLE_ENABLE_FIREWALL:-1}" != 1 ]]; then
  echo "==> [85] Firewall disabled (RIPPLE_ENABLE_FIREWALL=0)"
  exit 0
fi
echo "==> [85] Firewall (ufw)"

ufw --force reset >/dev/null
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp  comment 'SSH'
ufw allow 53      comment 'DNS'
ufw allow 80/tcp  comment 'Web (every .rpl site)'
ufw allow 25/tcp  comment 'SMTP'
ufw allow 587/tcp comment 'SMTP submission'
ufw allow 110/tcp comment 'POP3'
ufw allow 143/tcp comment 'IMAP'
ufw allow 445/tcp comment 'SMB file shares'
if ! ufw --force enable; then
  echo "WARNING: could not enable ufw (container/chroot?) — rules are saved for next boot" >&2
fi
ufw status verbose || true
