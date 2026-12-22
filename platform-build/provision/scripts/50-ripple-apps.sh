#!/usr/bin/env bash
# Presentation system (SlideSynq): its service, plus the nginx front door for
# ripple.<tld>, which also leads to the control panel (58-control-panel.sh).
# If an app's code (with a start.sh) is present in files/<app>/ it is installed
# and enabled; otherwise a placeholder is left so it can be dropped in later
# with:  sudo ripple-install-app <app> <source-dir>
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"
echo "==> [50] Presentation system"

getent passwd ripple-app >/dev/null || \
  useradd --system --home /var/lib/ripple --shell /usr/sbin/nologin ripple-app

# From earlier versions: the control panel now runs as root (58-control-panel.sh)
rm -f /etc/sudoers.d/ripple-app

app=slidesynq
port=8080
panel_port=8090

# SlideSynq presenter password (SLIDESYNQ_KEY), generated once per server
if [[ ! -f /etc/ripple/slidesynq.env ]] || ! grep -q '^SLIDESYNQ_KEY=' /etc/ripple/slidesynq.env; then
  printf 'SLIDESYNQ_KEY=%s\n' "$(openssl rand -hex 12)" >> /etc/ripple/slidesynq.env
fi
chmod 600 /etc/ripple/slidesynq.env

install -d -o ripple-app -g ripple-app -m 0750 "/var/lib/ripple/${app}"
install -d -m 0755 "/opt/ripple/${app}"
[[ -f "/etc/ripple/${app}.env" ]] || \
  printf '# Extra environment for %s\n' "$app" > "/etc/ripple/${app}.env"

cat > "/etc/systemd/system/ripple-${app}.service" <<EOF
[Unit]
Description=RIPPLE SlideSynq presentation server
After=network.target
ConditionPathExists=/opt/ripple/${app}/.ripple-installed

[Service]
Type=simple
User=ripple-app
Group=ripple-app
WorkingDirectory=/opt/ripple/${app}
Environment=HOST=127.0.0.1
Environment=PORT=${port}
Environment=DATA_DIR=/var/lib/ripple/${app}
EnvironmentFile=-/etc/ripple/${app}.env
ExecStart=/usr/local/sbin/ripple-app-start ${app}
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

src="$RIPPLE_FILES_DIR/${app}"
if [[ -f "$src/start.sh" || -f "$src/package.json" ]]; then
  /usr/local/sbin/ripple-install-app "$app" "$src"
else
  echo "    ${app}: no code supplied yet — install later with ripple-install-app"
fi
systemctl daemon-reload

key="$(sed -n 's/^SLIDESYNQ_KEY=//p' /etc/ripple/slidesynq.env)"
echo "SlideSynq presenter: http://${RIPPLE_DOMAIN}/presenter?key=${key}   audience: http://${RIPPLE_DOMAIN}/audience" \
  >> /root/ripple/credentials.txt

# WebSocket upgrade map (SlideSynq is RFC 6455 WebSockets)
cat > /etc/nginx/conf.d/ripple-websocket.conf <<'EOF'
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}
EOF

install -d /var/www/ripple-landing/_ripple
cp "$RIPPLE_FILES_DIR/landing/not-installed.html" /var/www/ripple-landing/_ripple/not-installed.html

cat > /etc/nginx/snippets/ripple-proxy.conf <<'EOF'
proxy_http_version 1.1;
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection $connection_upgrade;
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_read_timeout 3600s;
proxy_send_timeout 3600s;
proxy_buffering off;
EOF

cat > /etc/nginx/sites-available/ripple <<EOF
server {
    include snippets/ripple-listen.conf;
    server_name ${RIPPLE_DOMAIN} www.${RIPPLE_DOMAIN};

    # Facilitator control panel (prefix stripped before it reaches the app)
    location /control/ {
        proxy_pass http://127.0.0.1:${panel_port}/;
        include snippets/ripple-proxy.conf;
    }
    location = /control { return 301 /control/; }

    # SlideSynq (participant-facing)
    location / {
        proxy_pass http://127.0.0.1:${port};
        include snippets/ripple-proxy.conf;
    }

    # Friendly page while an app isn't installed / running yet
    error_page 502 503 504 /_ripple/not-installed.html;
    location ^~ /_ripple/ {
        root /var/www/ripple-landing;
        internal;
    }
}
EOF
ln -sf /etc/nginx/sites-available/ripple /etc/nginx/sites-enabled/ripple
nginx -t && systemctl reload nginx
