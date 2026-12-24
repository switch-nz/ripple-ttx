#!/usr/bin/env bash
# Build RIPPLE on an existing Ubuntu Server 26.04 machine (online), by hand.
# Runs exactly the same steps as the images and the Packer VM.
#
#   sudo platform-build/provision/install.sh                          everything
#   sudo platform-build/provision/install.sh --without ctf,shares     everything but these
#   sudo platform-build/provision/install.sh --only mail,social       just these (and what they run on)
#   sudo platform-build/provision/install.sh ctf                      add one to a server that has RIPPLE
#   sudo platform-build/provision/install.sh 30 40                    just these numbered steps
#
# Components: wordpress mail presentation social viruspartial ctf cyberchef
#             shares control-panel firewall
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

COMPONENTS=(wordpress mail presentation social viruspartial ctf cyberchef shares control-panel firewall)
steps_of() {
  case "$1" in
    wordpress) echo 20 ;; mail) echo 30 40 ;; presentation) echo 50 ;; social) echo 55 ;; viruspartial) echo 57 ;;
    ctf) echo 60 ;; cyberchef) echo 65 ;; shares) echo 70 ;; control-panel) echo 80 ;; firewall) echo 85 ;;
    *) echo "There is no component called '$1'. Choose from: ${COMPONENTS[*]}" >&2; exit 2 ;;
  esac
}
switch() {  # switch <component> <1|0>
  steps_of "$1" >/dev/null
  local v="${1^^}"; v="${v//-/_}"; [[ "$v" == CTF ]] && v=CTFD
  export "RIPPLE_ENABLE_$v=$2"
}
steps=()
case "${1:-}" in
  --without|--only)
    [[ $# -eq 2 && -n "$2" ]] || { echo "Usage: $0 $1 component,component" >&2; exit 2; }
    IFS=', ' read -ra chosen <<< "$2"
    if [[ "$1" == --only ]]; then
      for c in "${COMPONENTS[@]}"; do [[ "$c" == firewall ]] || switch "$c" 0; done
      for c in "${chosen[@]}"; do switch "$c" 1; done
    else
      for c in "${chosen[@]}"; do switch "$c" 0; done
    fi ;;
  *)
    adding=0
    for a in "$@"; do
      if [[ "$a" =~ ^[0-9][0-9]$ ]]; then steps+=("$a"); continue; fi
      s="$(steps_of "$a")"; switch "$a" 1; adding=1
      read -ra s <<< "$s"; steps+=("${s[@]}")
    done
    if [[ "$adding" == 1 ]]; then
      [[ -f /etc/ripple/ripple.env ]] || { echo "RIPPLE isn't on this server yet. To install only some of it, use: $0 --only $*" >&2; exit 1; }
      # What depends on which components are here: front page, control panel's lists, open ports
      steps+=(45 75)
      if [[ " $* " != *" presentation "* ]]; then switch presentation 0; fi   # if it's installed, it stays
      if [[ -f /opt/ripple/control-panel/.ripple-installed ]]; then steps+=(80); fi
      if ufw status 2>/dev/null | grep -q '^Status: active'; then steps+=(85); fi
      if [[ " $* " == *" control-panel "* && ! -f /etc/dovecot/dovecot.conf.dist && " $* " != *" mail "* ]]; then
        echo "The control panel needs mail. Use: $0 mail control-panel" >&2; exit 1
      fi
    fi ;;
esac

export RIPPLE_CONFIG_DIR="$HERE/config" RIPPLE_FILES_DIR="$HERE/files"
export RIPPLE_OFFLINE=0 RIPPLE_FIRSTBOOT=1   # FIRSTBOOT=1: don't generalise/zero this machine
export RIPPLE_VERSION="${RIPPLE_VERSION:-manual-$(date -u +%Y%m%d)}"
export RIPPLE_GIT_SHA="${RIPPLE_GIT_SHA:-$(git -C "$RIPPLE" rev-parse --short HEAD 2>/dev/null || echo unknown)}"

log=/var/log/ripple-install.log
echo "RIPPLE manual install ${RIPPLE_VERSION} — log: $log"
for s in "$HERE"/scripts/[0-9][0-9]-*.sh; do
  n="$(basename "$s" | cut -c1-2)"
  if [[ ${#steps[@]} -gt 0 && " ${steps[*]} " != *" $n "* ]]; then continue; fi
  bash "$s" 2>&1 | tee -a "$log"
done

# What the control panel needs to update this server later, with no internet. Not after a few steps by hand
if [[ ${#steps[@]} -eq 0 || "${adding:-0}" == 1 ]]; then
  kept=/opt/ripple-installer
  install -d "$kept"
  if [[ "$HERE" != "$kept/provision" ]]; then
    rm -rf "$kept/provision"
    cp -R "$HERE" "$kept/provision"
  fi
  if [[ "${adding:-0}" == 1 ]]; then
    # Only what was added changes. The other components stay as they were chosen
    if [[ -f "$kept/build.env" ]]; then
      for a in "$@"; do
        v="${a^^}"; v="${v//-/_}"; [[ "$v" == CTF ]] && v=CTFD
        sed -i "s/^RIPPLE_ENABLE_$v=.*/RIPPLE_ENABLE_$v=1/" "$kept/build.env"
      done
    fi
  else
    # shellcheck source=SCRIPTDIR/config/lib/common.sh
    (umask 077; source "$HERE/config/lib/common.sh"; installer_settings > "$kept/build.env")
    echo "RIPPLE $RIPPLE_VERSION ($RIPPLE_GIT_SHA) Ubuntu $UBUNTU_VERSION $(dpkg --print-architecture)" > "$kept/VERSION"
  fi
fi
echo
echo "Done. Credentials: /root/ripple/credentials.txt"
