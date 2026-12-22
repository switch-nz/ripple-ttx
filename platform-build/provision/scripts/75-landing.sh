#!/usr/bin/env bash
# Landing page, linking whatever is installed on this server.
set -euo pipefail
: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
# shellcheck source=SCRIPTDIR/../config/lib/common.sh
source "$RIPPLE_CONFIG_DIR/lib/common.sh"
echo "==> [75] Landing page"

links=""
link() { links+="    <li><a href=\"$1\">$1</a><span>$2</span></li>"$'\n'; }
site() { if [[ -e "/etc/nginx/sites-enabled/$1" ]]; then link "http://$2/" "$3"; fi; }

if ripple_has PRESENTATION; then link "http://${RIPPLE_DOMAIN}/audience" presentation; fi
site webmail                      "mail.${RIPPLE_TLD}"         webmail
site "why.${RIPPLE_TLD}"          "why.${RIPPLE_TLD}"          "social media"
site "fakebook.${RIPPLE_TLD}"     "fakebook.${RIPPLE_TLD}"     "social media"
site "linkup.${RIPPLE_TLD}"       "linkup.${RIPPLE_TLD}"       "social media"
site "things.${RIPPLE_TLD}"       "things.${RIPPLE_TLD}"       news
site "ctf.${RIPPLE_TLD}"          "ctf.${RIPPLE_TLD}"          CTF
site "cyberchef.${RIPPLE_TLD}"    "cyberchef.${RIPPLE_TLD}"    CyberChef
site "viruspartial.${RIPPLE_TLD}" "viruspartial.${RIPPLE_TLD}" "file checker"
shares=""
if ripple_has SHARES; then shares="File shares: <code>\\\\${RIPPLE_DOMAIN}\\injects</code>"; fi

page="$(cat "$RIPPLE_FILES_DIR/landing/index.html")"
page="${page//@LINKS@/"$links"}"; page="${page//@SHARES@/"$shares"}"; page="${page//@TLD@/"$RIPPLE_TLD"}"
install -d /var/www/ripple-landing
printf '%s\n' "$page" > /var/www/ripple-landing/index.html
