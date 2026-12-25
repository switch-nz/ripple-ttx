#!/usr/bin/env bash
# Roundcube (upstream "complete" tarball) on nginx, SQLite backend.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"
ripple_on MAIL || { echo "==> [40] Webmail: left out"; exit 0; }
echo "==> [40] Roundcube ${ROUNDCUBE_VERSION}"

RC=/var/www/roundcube
RC_DATA=/var/lib/roundcube
PHP_VER="$(cat /etc/ripple/php-version)"

RC_TGZ="$RIPPLE_CACHE/roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz"
fetch "https://github.com/roundcube/roundcubemail/releases/download/${ROUNDCUBE_VERSION}/roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz" \
      "$RC_TGZ" "$ROUNDCUBE_SHA256"
rm -rf "$RC"; install -d "$RC"
tar -xzf "$RC_TGZ" -C "$RC" --strip-components=1
rm -rf "$RC/installer"

install -d -o www-data -g www-data -m 0750 "$RC_DATA"
des_key="$(openssl rand -base64 18 | tr -d '\n' | cut -c1-24)"

cat > "$RC/config/config.inc.php" <<EOF
<?php
\$config = [];
\$config['db_dsnw'] = 'sqlite:///${RC_DATA}/roundcube.db?mode=0640';
\$config['imap_host'] = 'localhost:143';
\$config['smtp_host'] = 'localhost:25';
\$config['smtp_user'] = '';
\$config['smtp_pass'] = '';
\$config['support_url'] = '';
\$config['product_name'] = 'Webmail';
// Users log in with their full address (several mail domains are hosted)
\$config['login_autocomplete'] = 2;
\$config['des_key'] = '${des_key}';
\$config['plugins'] = ['archive', 'zipdownload', 'markasjunk'];
\$config['skin'] = 'elastic';
\$config['enable_installer'] = false;
// The control panel sorts the facilitator's mail into a folder for each team, so show new mail in all of them
\$config['check_all_folders'] = true;
// Offline: spellcheck would call an external service
\$config['enable_spellcheck'] = false;
\$config['log_driver'] = 'file';
EOF

# Custom skins (e.g. Outlook / Gmail styles) dropped into files/roundcube-skins/<skin>/
for d in "$RIPPLE_FILES_DIR"/roundcube-skins/*/; do
  [[ -d "$d" ]] || continue
  name="$(basename "$d")"
  echo "    adding skin: $name"
  rsync -a "$d" "$RC/skins/$name/"
done

chown -R root:www-data "$RC"
chmod -R g-w "$RC"
chown -R www-data:www-data "$RC/temp" "$RC/logs"
chmod 0640 "$RC/config/config.inc.php"

# Create the database, or bring an existing one up to date. Roundcube creates
# its own tables the first time it opens an empty SQLite file, and initdb.sh
# then reports they already exist, so judge by the result instead.
db_ready() {
  [[ -s "$RC_DATA/roundcube.db" ]] && runuser -u www-data -- php -r \
    '$d = new PDO("sqlite:" . $argv[1]); exit($d->query("SELECT count(*) FROM system")->fetchColumn() > 0 ? 0 : 1);' \
    "$RC_DATA/roundcube.db" >/dev/null 2>&1
}
if db_ready; then
  ( cd "$RC" && runuser -u www-data -- bin/updatedb.sh --package=roundcube --dir="$RC/SQL" )
else
  ( cd "$RC" && runuser -u www-data -- bin/initdb.sh --dir="$RC/SQL" ) >/dev/null 2>&1 || true
  db_ready || { echo "Roundcube's database could not be created" >&2; exit 1; }
fi

cat > /etc/nginx/sites-available/webmail <<EOF
server {
    include snippets/ripple-listen.conf;
    server_name mail.${RIPPLE_TLD} webmail.${RIPPLE_TLD} *.mail.${RIPPLE_TLD};
    root ${RC}/public_html;
    index index.php;

    location / { try_files \$uri \$uri/ /index.php?\$args; }

    # Roundcube 1.7 serves styles and scripts as /static.php/skins/..., so match
    # .php followed by a path as well
    location ~ \.php(/|\$) {
        include snippets/fastcgi-php.conf;
        fastcgi_pass unix:/run/php/php${PHP_VER}-fpm.sock;
    }
}
EOF
ln -sf /etc/nginx/sites-available/webmail /etc/nginx/sites-enabled/webmail
nginx -t && systemctl reload nginx
