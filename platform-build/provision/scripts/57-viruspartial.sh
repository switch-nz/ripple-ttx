#!/usr/bin/env bash
# VirusPartial (static, fully offline) at viruspartial.<tld>: a pretend file
# checker with prepared results. Skipped if its code isn't in files/viruspartial.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

ripple_on VIRUSPARTIAL || { echo "==> [57] VirusPartial: left out"; exit 0; }
echo "==> [57] VirusPartial"
src="$RIPPLE_FILES_DIR/viruspartial"
if [[ ! -f "$src/index.html" ]]; then
  echo "    no code in provision/files/viruspartial/, skipping"
  exit 0
fi

# In /var/www/html/<host>, so the control panel finds it and can deface it or
# take it offline. Copied over the top: results added on this server are kept.
site="viruspartial.${RIPPLE_TLD}"
root="/var/www/html/${site}"
install -d "$root"
cp -R "$src/." "$root/"
chown -R root:root "$root"; chmod -R a+rX "$root"

cat > "/etc/nginx/sites-available/${site}" <<EOF
server {
    include snippets/ripple-listen.conf;
    server_name ${site};
    root ${root};
    index index.html;
    # A result added during an exercise shows up straight away
    location /results/ { add_header Cache-Control no-store; try_files \$uri =404; }
    location ~ /\. { deny all; }
    location / { try_files \$uri \$uri/ =404; }
}
EOF
ln -sf "/etc/nginx/sites-available/${site}" "/etc/nginx/sites-enabled/${site}"
nginx -t && systemctl reload nginx
