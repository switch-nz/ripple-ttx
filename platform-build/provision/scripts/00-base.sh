#!/usr/bin/env bash
# Base packages, debconf presets and RIPPLE directory layout.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

echo "==> [00] Base system (offline=${RIPPLE_OFFLINE})"

# Non-interactive Postfix install
debconf-set-selections <<EOF
postfix postfix/main_mailer_type select Internet Site
postfix postfix/mailname string mail.${MAIL_DOMAIN}
EOF

mapfile -t PKGS < <(ripple_packages)
apt_get update
# Bring the base up to date (offline: from the local repo). --no-remove makes
# apt stop rather than remove anything; a partial refresh is not fatal.
if ! apt_get -y full-upgrade --no-remove; then
  echo "WARNING: base system refresh incomplete — continuing with RIPPLE install" >&2
fi
apt_get -y install --no-remove --no-install-recommends "${PKGS[@]}"

# Shared layout
install -d -m 0755 /etc/ripple /opt/ripple /var/lib/ripple /var/www/html "$RIPPLE_CACHE"
install -d -m 0700 /root/ripple

# Generated credentials live here (root only)
CREDS=/root/ripple/credentials.txt
# On a re-run, keep the control panel line: its password is only shown once
panel_line="$(grep -s '^Control panel:' "$CREDS" || true)"
: > "$CREDS"
chmod 600 "$CREDS"
{
  echo "# RIPPLE generated credentials — $(date -u +%F)"
  echo "WordPress admin (all sites): ${WP_ADMIN_USER} / ${WP_ADMIN_PASSWORD}"
  if [[ -n "$panel_line" ]]; then echo "$panel_line"; fi
} >> "$CREDS"

# Editable lists, kept on the VM so helpers can be re-run later
cp "$RIPPLE_CONFIG_DIR/sites.list"      /etc/ripple/sites.list
cp "$RIPPLE_CONFIG_DIR/mail-users.list" /etc/ripple/mail-users.list
chmod 600 /etc/ripple/mail-users.list

# Build-time settings for the helper scripts
cat > /etc/ripple/ripple.env <<EOF
RIPPLE_TLD=${RIPPLE_TLD}
RIPPLE_DOMAIN=${RIPPLE_DOMAIN}
MAIL_DOMAIN=${MAIL_DOMAIN}
WP_ADMIN_USER=${WP_ADMIN_USER}
WP_ADMIN_EMAIL=${WP_ADMIN_EMAIL}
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

hostnamectl set-hostname ripple 2>/dev/null || echo ripple > /etc/hostname
grep -q '^127\.0\.1\.1' /etc/hosts \
  && sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t${RIPPLE_DOMAIN} ripple/" /etc/hosts \
  || printf '127.0.1.1\t%s ripple\n' "$RIPPLE_DOMAIN" >> /etc/hosts
