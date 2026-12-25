#!/usr/bin/env bash
# Download the non-apt payload once (architecture independent), and check it against images/defaults.env.
set -euo pipefail
# shellcheck source=SCRIPTDIR/../../provision/config/lib/common.sh
source /src/provision/config/lib/common.sh
C=/out/work/payload/cache

fetch "https://github.com/wp-cli/wp-cli/releases/download/v${WP_CLI_VERSION}/wp-cli-${WP_CLI_VERSION}.phar" \
      "$C/wp-cli.phar" "$WP_CLI_SHA256"
fetch "https://wordpress.org/wordpress-${WORDPRESS_VERSION}.tar.gz" "$C/wordpress-latest.tar.gz" "$WORDPRESS_SHA256"
fetch "https://github.com/roundcube/roundcubemail/releases/download/${ROUNDCUBE_VERSION}/roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz" \
      "$C/roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz" "$ROUNDCUBE_SHA256"
fetch "https://github.com/gchq/CyberChef/releases/download/v${CYBERCHEF_VERSION}/CyberChef_${CYBERCHEF_COMMIT}.zip" \
      "$C/CyberChef_v${CYBERCHEF_VERSION}.zip" "$CYBERCHEF_SHA256"
ls -lh "$C"
