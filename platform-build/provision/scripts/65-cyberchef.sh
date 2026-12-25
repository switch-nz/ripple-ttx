#!/usr/bin/env bash
# CyberChef (static, fully offline) at cyberchef.<tld>.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

ripple_on CYBERCHEF || { echo "==> [65] CyberChef: left out"; exit 0; }
echo "==> [65] CyberChef ${CYBERCHEF_VERSION}"

zip="$RIPPLE_CACHE/CyberChef_v${CYBERCHEF_VERSION}.zip"
fetch "https://github.com/gchq/CyberChef/releases/download/v${CYBERCHEF_VERSION}/CyberChef_${CYBERCHEF_COMMIT}.zip" "$zip" "$CYBERCHEF_SHA256"

root=/var/www/cyberchef
rm -rf "$root"; install -d "$root"
unzip -q -o "$zip" -d "$root"
html="$(find "$root" -maxdepth 1 -name 'CyberChef_*.html' | head -n1)"
[[ -n "$html" ]] || { echo "CyberChef HTML not found in $zip" >&2; exit 1; }
mv "$html" "$root/index.html"
chown -R root:root "$root"; chmod -R a+rX "$root"

cat > "/etc/nginx/sites-available/cyberchef.${RIPPLE_TLD}" <<EOF
server {
    include snippets/ripple-listen.conf;
    server_name cyberchef.${RIPPLE_TLD};
    root ${root};
    index index.html;
    location / { try_files \$uri \$uri/ =404; }
}
EOF
ln -sf "/etc/nginx/sites-available/cyberchef.${RIPPLE_TLD}" "/etc/nginx/sites-enabled/cyberchef.${RIPPLE_TLD}"
nginx -t && systemctl reload nginx
