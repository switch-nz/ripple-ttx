#!/usr/bin/env bash
# Assemble the /ripple payload that goes onto an ISO or Pi image.
#   stage.sh <amd64|arm64>
set -euo pipefail
arch="${1:?arch}"
S="/out/work/stage-${arch}/ripple"
rm -rf "$S"; mkdir -p "$S"

cp -a /src/provision           "$S/provision"
cp -a "/out/work/repo-${arch}" "$S/repo"
rm -f "$S/repo/.stamp"
cp -a /out/work/payload/cache  "$S/cache"
# Architecture-specific payload (Docker images for CTFd)
if [[ -d "/out/work/payload-${arch}" ]]; then
  cp -a "/out/work/payload-${arch}/." "$S/cache/"
  rm -f "$S/cache/.stamp"
fi
cp /src/images/lib/target/firstboot.sh /src/images/lib/target/ripple-firstboot.service "$S/"

# Settings for first boot (bash-quoted, sourced by firstboot.sh)
{
  for v in RIPPLE_TLD RIPPLE_DOMAIN MAIL_DOMAIN WP_ADMIN_USER WP_ADMIN_PASSWORD WP_ADMIN_EMAIL \
           PARTICIPANT_SMB_USER PARTICIPANT_SMB_PASSWORD ${!RIPPLE_ENABLE_@} RIPPLE_SOCIAL_SITES CTFD_USER_MODE RIPPLE_USER \
           ROUNDCUBE_VERSION CYBERCHEF_VERSION CYBERCHEF_COMMIT CTFD_IMAGE CTFD_DB_IMAGE CTFD_CACHE_IMAGE \
           RIPPLE_VERSION RIPPLE_GIT_SHA; do
    printf '%s=%q\n' "$v" "${!v}"
  done
  # The published password is replaced at first start
  if [[ "$RIPPLE_PASSWORD" == ripple ]]; then echo RIPPLE_NEW_PASSWORD=1; fi
} > "$S/build.env"
chmod 600 "$S/build.env"

render() {  # render <template> <dest>
  local tpl
  tpl="$(cat "$1")"
  tpl="${tpl//@USER@/$RIPPLE_USER}"
  tpl="${tpl//@PWHASH@/$PWHASH}"
  printf '%s\n' "$tpl" > "$2"
}
PWHASH="$(openssl passwd -6 "$RIPPLE_PASSWORD")"

# ISO: Ubuntu autoinstall via cloud-init NoCloud, read from /cdrom/ripple/nocloud/
mkdir -p "$S/nocloud"
render /src/images/lib/target/autoinstall.yaml.in "$S/nocloud/user-data"
printf 'instance-id: ripple-install\n' > "$S/nocloud/meta-data"

# Pi: cloud-init user-data for the preinstalled server image's boot partition
if [[ "$arch" == arm64 ]]; then
  render /src/images/lib/target/pi-user-data.in "/out/work/pi-user-data"
fi

printf 'RIPPLE %s (%s) Ubuntu %s %s\n' "$RIPPLE_VERSION" "$RIPPLE_GIT_SHA" "$UBUNTU_VERSION" "$arch" > "$S/VERSION"
echo "    staged $(du -sh "$S" | cut -f1)"
