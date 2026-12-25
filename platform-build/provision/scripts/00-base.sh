#!/usr/bin/env bash
# Base packages, debconf presets and RIPPLE directory layout.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

echo "==> [00] Base system (offline=${RIPPLE_OFFLINE})"
check_components

# Non-interactive Postfix install
debconf-set-selections <<EOF
postfix postfix/main_mailer_type select Internet Site
postfix postfix/mailname string mail.${MAIL_DOMAIN}
EOF

# RIPPLE_PACKAGES=0: ripple-care has checked they're all here, and a small update file has none
if [[ "${RIPPLE_PACKAGES:-1}" == 1 ]]; then
  mapfile -t PKGS < <(ripple_packages)
  apt_get update
  # Bring the base up to date (offline: from the local repo). --no-remove makes
  # apt stop rather than remove anything; a partial refresh is not fatal.
  if ! apt_get -y full-upgrade --no-remove; then
    echo "WARNING: base system refresh incomplete — continuing with RIPPLE install" >&2
  fi
  apt_get -y install --no-remove --no-install-recommends "${PKGS[@]}"
fi

# Shared layout
install -d -m 0755 /etc/ripple /opt/ripple /var/lib/ripple /var/www/html "$RIPPLE_CACHE"
install -d -m 0700 /root/ripple

# Generated credentials live here (root only). Each step records its own.
[[ -f "$CREDS" ]] || echo "# Passwords for this RIPPLE server. Facilitators only." > "$CREDS"
chmod 600 "$CREDS"

# Editable lists, kept on the VM so helpers can be re-run later
cp "$RIPPLE_CONFIG_DIR/sites.list"      /etc/ripple/sites.list

# Build-time settings for the helper scripts
cat > /etc/ripple/ripple.env <<EOF
RIPPLE_TLD=${RIPPLE_TLD}
RIPPLE_DOMAIN=${RIPPLE_DOMAIN}
MAIL_DOMAIN=${MAIL_DOMAIN}
WP_ADMIN_USER=${WP_ADMIN_USER}
WP_ADMIN_EMAIL=${WP_ADMIN_EMAIL}
PARTICIPANT_SMB_USER=${PARTICIPANT_SMB_USER:-participant}
EOF
chmod 600 /etc/ripple/ripple.env

# Release stamp (set by the image builder / CI; "dev" for ad-hoc builds)
cat > /etc/ripple/release <<EOF
RIPPLE_VERSION=${RIPPLE_VERSION:-dev}
RIPPLE_GIT_SHA=${RIPPLE_GIT_SHA:-unknown}
BUILT=$(date -u +%FT%TZ)
EOF

# Helper commands
install -m 0755 "$RIPPLE_CONFIG_DIR"/bin/ripple-* /usr/local/sbin/
install -D -m 0644 "$RIPPLE_CONFIG_DIR/lib/common.sh" /usr/local/lib/ripple/common.sh
install -m 0644 "$RIPPLE_CONFIG_DIR/lib/social-account.php" /usr/local/lib/ripple/social-account.php

# What an update has to be signed with. An image that wasn't signed has none, and leaves one that's here alone
if [[ -f "$RIPPLE_CONFIG_DIR/update-key.pem" ]]; then
  install -m 0644 "$RIPPLE_CONFIG_DIR/update-key.pem" /usr/local/lib/ripple/update-key.pem
fi

# An update or a restore that a power cut stopped is finished when the server starts again
cat > /etc/systemd/system/ripple-care-resume.service <<'EOF'
[Unit]
Description=RIPPLE: finish an update or a restore that was cut off
After=network.target mariadb.service docker.service nginx.service
ConditionPathExists=/var/lib/ripple/care/journal.json

[Service]
Type=exec
ExecStart=/usr/local/sbin/ripple-care resume

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable ripple-care-resume.service

hostnamectl set-hostname ripple 2>/dev/null || echo ripple > /etc/hostname
grep -q '^127\.0\.1\.1' /etc/hosts \
  && sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t${RIPPLE_DOMAIN} ripple/" /etc/hosts \
  || printf '127.0.1.1\t%s ripple\n' "$RIPPLE_DOMAIN" >> /etc/hosts
