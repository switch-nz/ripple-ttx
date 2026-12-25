#!/usr/bin/env bash
# CTFd at ctf.<tld>, run with Docker Compose (CTFd + MariaDB + Redis).
# Offline images come from the payload ($RIPPLE_CACHE/docker-images.tar);
# a Packer (online) build pulls them instead. CTFd listens on 127.0.0.1 only —
# Docker-published ports bypass ufw, so nothing is published on the LAN.
#
# RIPPLE look: the "ripple" theme (player side) and the "ripple" plugin
# (admin panel skin, and the theme pre-selected for the setup wizard) are
# copied from provision/files/ctfd/ and bind-mounted read-only into the
# container. No CTFd core files are changed, so image upgrades stay clean.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

ripple_on CTFD || { echo "==> [60] CTFd: left out"; exit 0; }
pinned=("$CTFD_IMAGE" "$CTFD_DB_IMAGE" "$CTFD_CACHE_IMAGE")   # with their checksums, for downloading
CTFD_IMAGE="${CTFD_IMAGE%@*}"; CTFD_DB_IMAGE="${CTFD_DB_IMAGE%@*}"; CTFD_CACHE_IMAGE="${CTFD_CACHE_IMAGE%@*}"
echo "==> [60] CTFd (${CTFD_IMAGE})"

systemctl enable --now docker

D=/opt/ripple/ctfd
V=/var/lib/ripple/ctfd
install -d -m 0750 "$D"
install -d "$V/mysql" "$V/redis"
# CTFd runs as uid 1001 inside its image (upstream compose chowns the same way)
install -d -o 1001 -g 1001 "$V/uploads" "$V/logs"

# --- RIPPLE theme + admin skin -------------------------------------------
# Source: provision/files/ctfd (override with RIPPLE_CTFD_LOOK_DIR).
CTFD_LOOK_SRC="${RIPPLE_CTFD_LOOK_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../files/ctfd" 2>/dev/null && pwd || true)}"
RIPPLE_LOOK_VOLUMES=""
if [[ -n "$CTFD_LOOK_SRC" && -d "$CTFD_LOOK_SRC/theme/ripple/static" && -f "$CTFD_LOOK_SRC/plugin/ripple/__init__.py" ]]; then
  echo "    installing the RIPPLE theme and admin skin"
  rm -rf "$D/themes/ripple" "$D/plugins/ripple"
  install -d -m 0755 "$D/themes" "$D/plugins"
  # Only what CTFd serves: templates + built static (no sources, no node_modules)
  install -d "$D/themes/ripple"
  cp -r "$CTFD_LOOK_SRC/theme/ripple/templates" "$CTFD_LOOK_SRC/theme/ripple/static" "$D/themes/ripple/"
  cp "$CTFD_LOOK_SRC/theme/ripple/LICENSE" "$D/themes/ripple/" 2>/dev/null || true
  cp -r "$CTFD_LOOK_SRC/plugin/ripple" "$D/plugins/ripple"
  find "$D/plugins/ripple" -name __pycache__ -prune -exec rm -rf {} +
  chmod -R a+rX "$D/themes" "$D/plugins"
  # Indented to sit under the ctfd service's volumes: list in compose.yaml
  RIPPLE_LOOK_VOLUMES="      - ${D}/themes/ripple:/opt/CTFd/CTFd/themes/ripple:ro
      - ${D}/plugins/ripple:/opt/CTFd/CTFd/plugins/ripple:ro"
else
  echo "    WARNING: RIPPLE CTFd theme not found (looked in '${CTFD_LOOK_SRC:-<none>}'); CTFd will use its stock look" >&2
fi

secret_file="$D/.env"
if [[ ! -f "$secret_file" ]]; then
  {
    echo "CTFD_SECRET_KEY=$(openssl rand -hex 32)"
    echo "CTFD_DB_PASSWORD=$(openssl rand -hex 16)"
    echo "CTFD_DB_ROOT_PASSWORD=$(openssl rand -hex 16)"
  } > "$secret_file"
  chmod 600 "$secret_file"
fi

cat > "$D/compose.yaml" <<EOF
# RIPPLE — CTFd. Managed by provision/scripts/60-ctfd.sh
name: ripple-ctfd
services:
  ctfd:
    image: ${CTFD_IMAGE}
    restart: always
    ports:
      - "127.0.0.1:8000:8000"
    environment:
      - SECRET_KEY=\${CTFD_SECRET_KEY}
      - DATABASE_URL=mysql+pymysql://ctfd:\${CTFD_DB_PASSWORD}@db/ctfd
      - REDIS_URL=redis://cache:6379
      - UPLOAD_FOLDER=/var/uploads
      - LOG_FOLDER=/var/log/CTFd
      - ACCESS_LOG=-
      - ERROR_LOG=-
      - WORKERS=1
      - REVERSE_PROXY=true
    volumes:
      - ${V}/logs:/var/log/CTFd
      - ${V}/uploads:/var/uploads
${RIPPLE_LOOK_VOLUMES}
    depends_on:
      - db
      - cache
    networks:
      - default
      - internal

  db:
    image: ${CTFD_DB_IMAGE}
    restart: always
    environment:
      - MARIADB_ROOT_PASSWORD=\${CTFD_DB_ROOT_PASSWORD}
      - MARIADB_USER=ctfd
      - MARIADB_PASSWORD=\${CTFD_DB_PASSWORD}
      - MARIADB_DATABASE=ctfd
      - MARIADB_AUTO_UPGRADE=1
    volumes:
      - ${V}/mysql:/var/lib/mysql
    networks:
      - internal
    command: [mysqld, --character-set-server=utf8mb4, --collation-server=utf8mb4_unicode_ci, --wait_timeout=28800, --log-warnings=0]

  cache:
    image: ${CTFD_CACHE_IMAGE}
    restart: always
    volumes:
      - ${V}/redis:/data
    networks:
      - internal

networks:
  default:
  internal:
    internal: true
EOF
# An empty RIPPLE_LOOK_VOLUMES leaves a blank line in the YAML, which is harmless.

# Images: offline payload first, otherwise pull (online builds)
saved="$RIPPLE_CACHE/docker-images.tar"
have_images() { docker image inspect "$CTFD_IMAGE" "$CTFD_DB_IMAGE" "$CTFD_CACHE_IMAGE" >/dev/null 2>&1; }
if [[ -s "$saved" ]]; then
  # Loading takes minutes on a Raspberry Pi, so not again when it's the same file
  this="$(stat -c '%s %Y' "$saved")"
  if have_images && [[ "$(cat "$D/.images-loaded" 2>/dev/null)" == "$this" ]]; then
    echo "    CTFd's images are loaded already"
  else
    echo "    loading CTFd images from the offline payload"
    docker load -i "$saved"
    echo "$this" > "$D/.images-loaded"
  fi
elif [[ "$RIPPLE_OFFLINE" == 1 ]] && have_images; then
  echo "    CTFd's images are here already"
elif [[ "$RIPPLE_OFFLINE" == 1 ]]; then
  echo "ERROR: offline and $RIPPLE_CACHE/docker-images.tar is missing" >&2
  exit 1
else
  for image in "${pinned[@]}"; do pull_image "$image"; done
fi

# Boot-time unit so CTFd comes up with the platform (and survives docker restarts)
cat > /etc/systemd/system/ripple-ctfd.service <<EOF
[Unit]
Description=RIPPLE CTFd (Docker Compose)
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${D}
ExecStart=/usr/bin/docker compose -f ${D}/compose.yaml --env-file ${secret_file} up -d --remove-orphans
ExecStop=/usr/bin/docker compose -f ${D}/compose.yaml --env-file ${secret_file} down

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable ripple-ctfd.service
# restart (not start) so a re-run picks up theme/plugin changes
systemctl restart ripple-ctfd.service

# Finish CTFd's setup before anyone can reach it: whoever opens a new CTFd first
# becomes its administrator.
if [[ ! -f /etc/ripple/ctfd.env ]]; then
  (umask 077; echo "CTFD_ADMIN_PASSWORD=$(new_password)" > /etc/ripple/ctfd.env)
fi
# shellcheck disable=SC1091
source /etc/ripple/ctfd.env
CTFD_ADMIN_PASSWORD="$CTFD_ADMIN_PASSWORD" CTFD_ADMIN_EMAIL="ctf-admin@${MAIL_DOMAIN}" \
  CTFD_USER_MODE="${CTFD_USER_MODE:-teams}" /usr/local/sbin/ripple-ctf-setup
credential "CTF" "http://ctf.${RIPPLE_TLD}/login  administrator: admin / ${CTFD_ADMIN_PASSWORD}"

cat > "/etc/nginx/sites-available/ctf.${RIPPLE_TLD}" <<EOF
server {
    include snippets/ripple-listen.conf;
    server_name ctf.${RIPPLE_TLD};
    client_max_body_size 64m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        include snippets/ripple-proxy.conf;
    }

    error_page 502 503 504 /_ripple/not-installed.html;
    location ^~ /_ripple/ {
        root /var/www/ripple-landing;
        internal;
    }
}
EOF
ln -sf "/etc/nginx/sites-available/ctf.${RIPPLE_TLD}" "/etc/nginx/sites-enabled/ctf.${RIPPLE_TLD}"
nginx -t
systemctl reload nginx
