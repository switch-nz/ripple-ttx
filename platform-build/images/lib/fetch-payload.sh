#!/usr/bin/env bash
# Download the non-apt payload once (architecture independent).
set -euo pipefail
C=/out/work/payload/cache
mkdir -p "$C"

get() {  # get <url> <file>
  if [[ -s "$C/$2" ]]; then echo "    cached: $2"; return; fi
  echo "    fetching: $2"
  curl -fsSL --retry 3 -o "$C/$2.part" "$1"
  mv "$C/$2.part" "$C/$2"
}

get https://raw.githubusercontent.com/wp-cli/builds/gh-pages/phar/wp-cli.phar wp-cli.phar
get "https://github.com/roundcube/roundcubemail/releases/download/${ROUNDCUBE_VERSION}/roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz" \
    "roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz"
get "https://github.com/gchq/CyberChef/releases/download/v${CYBERCHEF_VERSION}/CyberChef_${CYBERCHEF_COMMIT}.zip" \
    "CyberChef_v${CYBERCHEF_VERSION}.zip"

# WordPress "latest" changes over time: refresh it on every build, keep it if offline
if curl -fsSL --retry 3 -o "$C/wordpress-latest.tar.gz.part" https://wordpress.org/latest.tar.gz; then
  mv "$C/wordpress-latest.tar.gz.part" "$C/wordpress-latest.tar.gz"
else
  rm -f "$C/wordpress-latest.tar.gz.part"
  [[ -s "$C/wordpress-latest.tar.gz" ]] || { echo "Could not download WordPress" >&2; exit 1; }
  echo "    WordPress download failed — reusing cached copy"
fi

tar -tzf "$C/wordpress-latest.tar.gz" >/dev/null
tar -tzf "$C/roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz" >/dev/null
[[ "$(head -c 2 "$C/CyberChef_v${CYBERCHEF_VERSION}.zip")" == "PK" ]] || { echo "CyberChef download is not a zip" >&2; exit 1; }
php_head="$(head -c 2 "$C/wp-cli.phar")"; [[ "$php_head" == "#!" || "$php_head" == "<?" ]]
ls -lh "$C"
