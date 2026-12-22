#!/usr/bin/env bash
# Social & news simulation sites: why (X), fakebook (Facebook), linkup
# (LinkedIn), things (news + quiz). Each app's code goes in
# provision/files/social/<app>/ (with its api.php front controller); apps whose
# folder is missing are skipped, so this is safe to run before the code is added.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

ripple_on SOCIAL || { echo "==> [55] Social & news sites: left out"; exit 0; }
echo "==> [55] Social & news sites"

# RIPPLE_SOCIAL_SITES picks some of them, e.g. "why,things"
IFS=', ' read -ra APPS <<< "${RIPPLE_SOCIAL_SITES:-why,fakebook,linkup,things}"
for app in "${APPS[@]}"; do
  case "$app" in why|fakebook|linkup|things) ;; *) echo "RIPPLE_SOCIAL_SITES: there is no site called '$app'" >&2; exit 1 ;; esac
done
src="$RIPPLE_FILES_DIR/social"
found=0
for app in "${APPS[@]}"; do [[ -f "$src/$app/api.php" ]] && found=1; done
if [[ "$found" -eq 0 ]]; then
  echo "    no app code in provision/files/social/ yet — skipping (see README there)"
  exit 0
fi

# One scoped database user for all four, as in the original build guide
cred=/etc/ripple/social.env
if [[ ! -f "$cred" ]]; then
  printf 'SOCIAL_DB_USER=social_apps\nSOCIAL_DB_PASS=%s\n' "$(openssl rand -hex 16)" > "$cred"
  chmod 600 "$cred"
fi
# Administrator password for these sites, also different on every server
grep -q '^SOCIAL_ADMIN_PASS=' "$cred" || printf 'SOCIAL_ADMIN_PASS=%s\n' "$(openssl rand -hex 8)" >> "$cred"
# The demo people's accounts share one password, so facilitators can post as them
grep -q '^SOCIAL_DEMO_PASS=' "$cred" || printf 'SOCIAL_DEMO_PASS=%s\n' "$(openssl rand -hex 8)" >> "$cred"
# shellcheck disable=SC1090
source "$cred"
PHP_VER="$(cat /etc/ripple/php-version)"

for app in "${APPS[@]}"; do
  [[ -f "$src/$app/api.php" ]] || { echo "    $app: no code, skipped"; continue; }
  echo "    $app: installing"
  db="${app}_db"
  mariadb <<SQL
CREATE DATABASE IF NOT EXISTS \`${db}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${SOCIAL_DB_USER}'@'localhost' IDENTIFIED BY '${SOCIAL_DB_PASS}';
ALTER USER '${SOCIAL_DB_USER}'@'localhost' IDENTIFIED BY '${SOCIAL_DB_PASS}';
GRANT ALL PRIVILEGES ON \`${db}\`.* TO '${SOCIAL_DB_USER}'@'localhost';
FLUSH PRIVILEGES;
SQL

  root="/var/www/${app}"
  install -d "$root"
  rsync -a --exclude '.git' "$src/$app/" "$root/"
  install -d "$root/uploads"
  chown -R www-data:www-data "$root"
  chmod 775 "$root/uploads"

  # Schema + demo content (config.php reads DB_USER / DB_PASS from the environment)
  if [[ -f "$root/setup.php" ]]; then
    (cd "$root" && runuser -u www-data -- env DB_USER="$SOCIAL_DB_USER" DB_PASS="$SOCIAL_DB_PASS" ADMIN_PASSWORD="$SOCIAL_ADMIN_PASS" DEMO_PASSWORD="$SOCIAL_DEMO_PASS" php setup.php) \
      || { echo "    $app: setup.php failed" >&2; exit 1; }
  fi

  cat > "/etc/nginx/sites-available/${app}.${RIPPLE_TLD}" <<EOF
server {
    include snippets/ripple-listen.conf;
    server_name ${app}.${RIPPLE_TLD};
    root ${root};
    index index.html;
    client_max_body_size 8m;

    location = /config.php { deny all; }
    # Facilitator material (exercise logins, seed data): never served
    location ^~ /data/ { deny all; }
    location /api/ { try_files \$uri /api.php\$is_args\$args; }
    location = /api { rewrite ^ /api.php last; }

    location ~ \.php\$ {
        include snippets/fastcgi-php.conf;
        fastcgi_pass unix:/run/php/php${PHP_VER}-fpm.sock;
        # Only the API front controller ever executes, whatever .php was asked for
        fastcgi_param SCRIPT_FILENAME \$document_root/api.php;
        fastcgi_param DB_USER ${SOCIAL_DB_USER};
        fastcgi_param DB_PASS ${SOCIAL_DB_PASS};
    }

    location / { try_files \$uri \$uri/ =404; }
}
EOF
  ln -sf "/etc/nginx/sites-available/${app}.${RIPPLE_TLD}" "/etc/nginx/sites-enabled/${app}.${RIPPLE_TLD}"
  demo=""; if [[ "$app" != things ]]; then demo="   demo accounts: password ${SOCIAL_DEMO_PASS}"; fi
  credential "Social ${app}" "http://${app}.${RIPPLE_TLD}/  administrator: admin / ${SOCIAL_ADMIN_PASS}${demo}"
done

nginx -t && systemctl reload nginx
