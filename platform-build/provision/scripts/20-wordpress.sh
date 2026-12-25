#!/usr/bin/env bash
# WP-CLI, cached WordPress core, and one WordPress site per line in sites.list.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

ripple_on WORDPRESS || { echo "==> [20] WordPress sites: left out"; exit 0; }
echo "==> [20] WordPress sites"

fetch "https://github.com/wp-cli/wp-cli/releases/download/v${WP_CLI_VERSION}/wp-cli-${WP_CLI_VERSION}.phar" \
      "$RIPPLE_CACHE/wp-cli.phar" "$WP_CLI_SHA256"
install -m 0755 "$RIPPLE_CACHE/wp-cli.phar" /usr/local/bin/wp
wp --allow-root --info >/dev/null

# Cached core: also lets ripple-wp-site create new sites later while offline. "latest" is only
# its name on the server. The version is in images/defaults.env
fetch "https://wordpress.org/wordpress-${WORDPRESS_VERSION}.tar.gz" "$RIPPLE_CACHE/wordpress-latest.tar.gz" "$WORDPRESS_SHA256"

# The theme and content for the sites in sites.list
if [[ -d "$RIPPLE_FILES_DIR/wordpress/theme" ]]; then
  install -d /opt/ripple/wordpress
  rsync -a --delete "$RIPPLE_FILES_DIR/wordpress/" /opt/ripple/wordpress/
  chown -R root:root /opt/ripple/wordpress; chmod -R u=rwX,go=rX /opt/ripple/wordpress
else
  echo "    no theme in provision/files/wordpress/, so the sites will be empty"
fi

# One administrator password for all the sites. Kept, so ripple-wp-site uses it for sites added later.
saved=/etc/ripple/wordpress.env
if [[ -z "${WP_ADMIN_PASSWORD:-}" && -f "$saved" ]]; then
  # shellcheck disable=SC1090
  source "$saved"
fi
WP_ADMIN_PASSWORD="${WP_ADMIN_PASSWORD:-$(new_password)}"
(umask 077; printf 'WP_ADMIN_PASSWORD=%q\n' "$WP_ADMIN_PASSWORD" > "$saved")
credential "WordPress admin (all sites)" "${WP_ADMIN_USER} / ${WP_ADMIN_PASSWORD}"

# sites.list format:  domain|Site Title|content folder     (# comments and blank lines ignored)
export WP_ADMIN_PASSWORD
while IFS='|' read -r domain title content; do
  domain="$(trim "$domain")"
  [[ -z "$domain" || "$domain" == \#* ]] && continue
  title="$(trim "${title:-$domain}")"; content="$(trim "${content:-}")"
  # The control panel makes these when an exercise needs them, and deletes them afterwards
  if { ripple_on CONTROL_PANEL || ripple_has CONTROL_PANEL; } && [[ ! -d "/var/www/html/$domain" \
       && -f "/opt/ripple/wordpress/content/${content:-${domain%%.*}}/site.json" ]]; then
    echo "    ${domain}: made when an exercise needs it"
    continue
  fi
  /usr/local/sbin/ripple-wp-site "$domain" "$title" "$content" </dev/null
done < /etc/ripple/sites.list
