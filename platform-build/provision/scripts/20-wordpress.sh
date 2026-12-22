#!/usr/bin/env bash
# WP-CLI, cached WordPress core, and one WordPress site per line in sites.list.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

echo "==> [20] WordPress sites"

fetch https://raw.githubusercontent.com/wp-cli/builds/gh-pages/phar/wp-cli.phar \
      "$RIPPLE_CACHE/wp-cli.phar"
install -m 0755 "$RIPPLE_CACHE/wp-cli.phar" /usr/local/bin/wp
wp --allow-root --info >/dev/null

# Cached core: also lets ripple-wp-site create new sites later while offline
fetch https://wordpress.org/latest.tar.gz "$RIPPLE_CACHE/wordpress-latest.tar.gz"

# sites.list format:  domain|Site Title     (# comments and blank lines ignored)
export WP_ADMIN_PASSWORD
while IFS='|' read -r domain title; do
  domain="$(echo "$domain" | xargs)"
  [[ -z "$domain" || "$domain" == \#* ]] && continue
  title="$(echo "${title:-$domain}" | xargs)"
  /usr/local/sbin/ripple-wp-site "$domain" "$title"
done < /etc/ripple/sites.list
