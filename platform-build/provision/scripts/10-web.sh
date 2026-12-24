#!/usr/bin/env bash
# nginx + php-fpm base configuration, landing page.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"

echo "==> [10] Web stack"

PHP_VER=$(php -r 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;')
echo "$PHP_VER" > /etc/ripple/php-version

# Shared PHP snippet so site configs don't hardcode the PHP version
cat > /etc/nginx/snippets/ripple-php.conf <<EOF
location ~ \.php\$ {
    include snippets/fastcgi-php.conf;
    fastcgi_pass unix:/run/php/php${PHP_VER}-fpm.sock;
}
EOF

# Listen snippets used by every RIPPLE server block. IPv6 only if the kernel
# has it (nginx refuses to start on [::]:80 when IPv6 is disabled).
echo "listen 80;"                > /etc/nginx/snippets/ripple-listen.conf
echo "listen 80 default_server;" > /etc/nginx/snippets/ripple-listen-default.conf
if [[ -e /proc/net/if_inet6 ]]; then
  echo "listen [::]:80;"                >> /etc/nginx/snippets/ripple-listen.conf
  echo "listen [::]:80 default_server;" >> /etc/nginx/snippets/ripple-listen-default.conf
fi

# Global http{} settings — only those the packaged nginx.conf doesn't already
# set (a duplicate directive is a hard error, and distros differ)
: > /etc/nginx/conf.d/ripple-global.conf
for kv in "server_names_hash_bucket_size 128" "server_tokens off" "client_max_body_size 64m"; do
  key="${kv%% *}"
  grep -Eq "^\s*${key}\s" /etc/nginx/nginx.conf || echo "${kv};" >> /etc/nginx/conf.d/ripple-global.conf
done
sed -i -E 's/^(\s*)server_tokens\s+[a-z]+;/\1server_tokens off;/' /etc/nginx/nginx.conf

cat > "/etc/php/${PHP_VER}/fpm/conf.d/90-ripple.ini" <<'EOF'
upload_max_filesize = 64M
post_max_size = 64M
memory_limit = 256M
max_execution_time = 120
EOF

# For the apps behind nginx: presentations, control panel, CTFd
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

# The control panel, on ripple.<tld> and at the server's address. Backups and updates are big, so
# they go straight to the panel, which refuses them at once unless a facilitator is signed in
cat > /etc/nginx/snippets/ripple-panel.conf <<'EOF'
location = /control { return 301 /control/; }
location /control/ {
    proxy_pass http://127.0.0.1:8090/;
    include snippets/ripple-proxy.conf;
}
location = /control/api/care/upload {
    proxy_pass http://127.0.0.1:8090/api/care/upload;
    include snippets/ripple-proxy.conf;
    proxy_request_buffering off;
    client_max_body_size 0;
    client_body_timeout 300s;
}
EOF

# Landing page on the default server (anything not matching a named site).
# 75-landing.sh writes the page once it's known what is installed.
install -d /var/www/ripple-landing

rm -f /etc/nginx/sites-enabled/default
cat > /etc/nginx/sites-available/00-landing <<'EOF'
server {
    include snippets/ripple-listen-default.conf;
    server_name _;
    root /var/www/ripple-landing;
    index index.html;
    location / { try_files $uri $uri/ =404; }

    # The control panel by the server's address, for the first-start wizard:
    # .rpl names don't work until the exercise's router points at this server
    include snippets/ripple-panel.conf;
    error_page 502 503 504 /_ripple/not-installed.html;
    location ^~ /_ripple/ { internal; }
}
EOF
ln -sf /etc/nginx/sites-available/00-landing /etc/nginx/sites-enabled/00-landing

nginx -t
systemctl enable --now "php${PHP_VER}-fpm" nginx mariadb
systemctl reload nginx
