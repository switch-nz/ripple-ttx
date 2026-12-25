#!/usr/bin/env bash
# Make the small file that updates a running RIPPLE server from its control panel.
#   build-update.sh <provision folder> <folder of downloads> <output folder>
# It holds the installer, the apps and the software that isn't in Ubuntu's packages, and
# works on every kind of computer. ripple-care installs it, with no internet. Ubuntu's own
# packages and CTFd's Docker images aren't in it: for those, use the full installer's USB stick.
# Settings come from the environment, as for stage.sh, and so does the key it's signed with (see sign.sh).
set -euo pipefail
from="${1:?provision folder}"; downloads="${2:?downloads folder}"; out="${3:?output folder}"
# shellcheck source=SCRIPTDIR/../../provision/config/lib/common.sh
source "$from/config/lib/common.sh"

S="$(mktemp -d)"; trap 'rm -rf "$S"' EXIT
mkdir -p "$S/ripple/cache"
cp -R "$from" "$S/ripple/provision"
for f in wp-cli.phar wordpress-latest.tar.gz "roundcubemail-${ROUNDCUBE_VERSION}-complete.tar.gz" "CyberChef_v${CYBERCHEF_VERSION}.zip"; do
  cp "$downloads/$f" "$S/ripple/cache/"
done
installer_settings > "$S/ripple/build.env"
printf 'RIPPLE %s (%s) Ubuntu %s any\n' "$RIPPLE_VERSION" "$RIPPLE_GIT_SHA" "$UBUNTU_VERSION" > "$S/ripple/VERSION"

bash "$(dirname "${BASH_SOURCE[0]}")/sign.sh" "$S/ripple"
signature=(); if [[ -f "$S/ripple/SHA256SUMS.sig" ]]; then signature=(ripple/SHA256SUMS.sig); fi

# What ripple-care reads to say what the file is goes first as well, so it needn't unpack the rest
file="$out/ripple-${RIPPLE_VERSION}.ripple-update"
tar -czf "$file" --owner=0 --group=0 -C "$S" ripple/SHA256SUMS "${signature[@]}" ripple/VERSION ripple/build.env ripple/provision/config/packages.list ripple
echo "    $(basename "$file")  $(du -h "$file" | cut -f1)"
