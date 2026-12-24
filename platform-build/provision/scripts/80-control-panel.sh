#!/usr/bin/env bash
# Facilitator control panel at http://ripple.<tld>/control/ (nginx is set up in
# 45-front-door.sh). Runs after the other components, so it can list the ones installed.
#
# It runs as root by design: it creates mail accounts, changes websites and
# resets the platform. Its login is the only thing protecting the server. It
# starts as ripple / ripple, and the panel asks for a new one until it's changed.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"
ripple_on CONTROL_PANEL || { echo "==> [80] Control panel: left out"; exit 0; }
echo "==> [80] Control panel"

cat > /etc/systemd/system/ripple-control-panel.service <<'EOF'
[Unit]
Description=RIPPLE Facilitator control panel
After=network.target postfix.service dovecot.service nginx.service
ConditionPathExists=/opt/ripple/control-panel/.ripple-installed

[Service]
Type=simple
WorkingDirectory=/opt/ripple/control-panel
Environment=HOST=127.0.0.1
Environment=PORT=8090
Environment=DATA_DIR=/var/lib/ripple/control-panel
Environment=PYTHONDONTWRITEBYTECODE=1
UMask=0002
EnvironmentFile=-/etc/ripple/control-panel.env
ExecStart=/usr/local/sbin/ripple-app-start control-panel
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload

src="$RIPPLE_FILES_DIR/control-panel"
if [[ -f "$src/start.sh" ]]; then
  /usr/local/sbin/ripple-install-app control-panel "$src"
else
  echo "    no code supplied; install later with: sudo ripple-install-app control-panel <folder>"
fi
