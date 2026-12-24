#!/usr/bin/env bash
# Installs only the CTF and one social site on a clean Ubuntu 26.04 machine,
# checks nothing else came with them, then adds mail and the control panel.
#   sudo bash tests/check-partial-install.sh --wipe      (test machines only)
set -uo pipefail
[[ "${1:-}" == --wipe && $EUID -eq 0 ]] || { sed -n '2,4p' "$0"; exit 2; }
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
fail=0
check() { local what="$1"; shift; if "$@"; then echo "PASS $what"; else echo "FAIL $what"; fail=1; fi; }
page() { curl -sL --noproxy '*' -H "Host: $1" "http://127.0.0.1$2"; }
code() { curl -s --noproxy '*' -o /dev/null -w '%{http_code}' -H "Host: $1" "http://127.0.0.1$2"; }
loads() { [[ "$(code "$1" "${2:-/}")" =~ ^(200|302)$ ]]; }
says() { grep -q "$3" <<<"$(page "$1" "$2")"; }  # not a pipe: grep stopping early would fail it
no() { ! "$@"; }
# It has stopped for good now and then on GitHub's machines. The log and the processes say where
install() { timeout -k 30 900 platform-build/provision/install.sh "$@" >/tmp/partial.log 2>&1 || { tail -40 /tmp/partial.log; ps axfo pid,etime,args | tail -60; echo "FAIL install $*"; exit 1; }; }

check "the control panel without mail is refused" no platform-build/provision/install.sh --without mail
check "an unknown component is refused" no platform-build/provision/install.sh --without nonsense

echo 'RIPPLE_SOCIAL_SITES=why' > platform-build/images/ripple.env
install --only ctf,social
check "the CTF loads" loads ctf.rpl
check "why loads" loads why.rpl
check "ripple.rpl shows the landing page" says ripple.rpl / "why.rpl"
check "the landing page leaves out what isn't here" no says ripple.rpl / "mail.rpl\|cyberchef"
check "fakebook isn't installed" test ! -e /var/www/fakebook
check "no mail server is running" no systemctl is-active -q postfix
check "no file shares are running" no systemctl is-active -q smbd

install mail control-panel
check "webmail loads" loads mail.rpl
check "the control panel loads" loads ripple.rpl /control/
check "the landing page now has webmail" says ripple.rpl / "mail.rpl"
check "the control panel lists why" grep -q "why.rpl" /var/lib/ripple/control-panel/config.json
install cyberchef
check "CyberChef can be added on its own" loads cyberchef.rpl
install presentation
check "the presentation system takes over ripple.rpl" says ripple.rpl /audience "<script"
check "the control panel can change its slides" grep -q '"slides_url": "http' /var/lib/ripple/control-panel/config.json
check "each password is recorded once" test -z "$(cut -d: -f1 /root/ripple/credentials.txt | sort | uniq -d)"
exit $fail
