#!/usr/bin/env bash
# Build RIPPLE on an existing Ubuntu Server 26.04 machine (online), by hand.
# Runs exactly the same steps as the images and the Packer VM.
#
#   git clone <this repo> && cd <repo>/ripple
#   sudo provision/install.sh            # all steps
#   sudo provision/install.sh 30 40      # only steps 30-mail and 40-roundcube
#
# Settings: images/defaults.env, overridden by images/ripple.env if present.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RIPPLE="$(dirname "$HERE")"

[[ $EUID -eq 0 ]] || { echo "Run as root: sudo $0 $*" >&2; exit 1; }
# shellcheck disable=SC1091
. /etc/os-release
if [[ "${ID:-}" != ubuntu || "${VERSION_ID:-}" != 26.04 ]]; then
  echo "WARNING: built and tested for Ubuntu Server 26.04 — this is ${PRETTY_NAME:-unknown}." >&2
  read -rp "Continue anyway? [y/N] " a; [[ "$a" == [yY]* ]] || exit 1
fi

set -a
# shellcheck source=SCRIPTDIR/../images/defaults.env
source "$RIPPLE/images/defaults.env"
# shellcheck disable=SC1091
[[ -f "$RIPPLE/images/ripple.env" ]] && source "$RIPPLE/images/ripple.env"
set +a

export RIPPLE_CONFIG_DIR="$HERE/config" RIPPLE_FILES_DIR="$HERE/files"
export RIPPLE_OFFLINE=0 RIPPLE_FIRSTBOOT=1   # FIRSTBOOT=1: don't generalise/zero this machine
export RIPPLE_VERSION="${RIPPLE_VERSION:-manual-$(date -u +%Y%m%d)}"
export RIPPLE_GIT_SHA="${RIPPLE_GIT_SHA:-$(git -C "$RIPPLE" rev-parse --short HEAD 2>/dev/null || echo unknown)}"

log=/var/log/ripple-install.log
echo "RIPPLE manual install ${RIPPLE_VERSION} — log: $log"
for s in "$HERE"/scripts/[0-9][0-9]-*.sh; do
  n="$(basename "$s" | cut -c1-2)"
  if [[ $# -gt 0 && ! " $* " == *" $n "* ]]; then continue; fi
  bash "$s" 2>&1 | tee -a "$log"
done
echo
echo "Done. Credentials: /root/ripple/credentials.txt"
