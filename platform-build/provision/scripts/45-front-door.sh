#!/usr/bin/env bash
# ripple.<tld>: the presentation system, or the landing page if it was left out,
# and the control panel at /control/. Also team.<tld>, where teams open their team sheet.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"
echo "==> [45] Front door (${RIPPLE_DOMAIN})"

if ripple_on PRESENTATION || ripple_has PRESENTATION; then
  home='    # SlideSynq (participant-facing)
    location / {
        proxy_pass http://127.0.0.1:8080;
        include snippets/ripple-proxy.conf;
    }'
else
  home='    root /var/www/ripple-landing;
    index index.html;
    location / { try_files $uri $uri/ =404; }'
fi

cat > /etc/nginx/sites-available/ripple <<EOF
server {
    include snippets/ripple-listen.conf;
    server_name ${RIPPLE_DOMAIN} www.${RIPPLE_DOMAIN};

    # Facilitator control panel (prefix stripped before it reaches the app)
    location /control/ {
        proxy_pass http://127.0.0.1:8090/;
        include snippets/ripple-proxy.conf;
    }
    location = /control { return 301 /control/; }

${home}

    # Friendly page while an app isn't installed / running yet
    error_page 502 503 504 /_ripple/not-installed.html;
    location ^~ /_ripple/ {
        root /var/www/ripple-landing;
        internal;
    }
}

# Team sheets. Only the panel's /team/ pages can be reached here, and they need a team's code
server {
    include snippets/ripple-listen.conf;
    server_name team.${RIPPLE_TLD};

    location / {
        proxy_pass http://127.0.0.1:8090/team/;
        include snippets/ripple-proxy.conf;
    }
    error_page 502 503 504 /_ripple/not-installed.html;
    location ^~ /_ripple/ {
        root /var/www/ripple-landing;
        internal;
    }
}
EOF
ln -sf /etc/nginx/sites-available/ripple /etc/nginx/sites-enabled/ripple
nginx -t && systemctl reload nginx
