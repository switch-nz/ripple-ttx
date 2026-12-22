# shellcheck shell=bash
# Shared helpers for RIPPLE provisioning scripts. Sourced, never executed.
#
# Modes:
#   Packer (default)     RIPPLE_OFFLINE unset — packages and payloads come from the internet.
#   Image first boot     RIPPLE_OFFLINE=1     — packages come from the local repo in
#                        /opt/ripple-installer/repo; payloads from /opt/ripple/cache.

: "${RIPPLE_CONFIG_DIR:=/tmp/ripple-config}"
: "${RIPPLE_FILES_DIR:=/tmp/ripple-files}"
: "${RIPPLE_CACHE:=/opt/ripple/cache}"
: "${RIPPLE_OFFLINE:=0}"
: "${RIPPLE_FIRSTBOOT:=0}"
export RIPPLE_CONFIG_DIR RIPPLE_FILES_DIR RIPPLE_CACHE RIPPLE_OFFLINE RIPPLE_FIRSTBOOT
export DEBIAN_FRONTEND=noninteractive

RIPPLE_LOCAL_LIST=/etc/apt/sources.list.d/ripple-local.list

# apt-get, restricted to the local repo when offline. Waits for apt locks
# (cloud-init / unattended-upgrades may hold them right after boot).
apt_get() {
  local opts=(-o DPkg::Lock::Timeout=600)
  if [[ "$RIPPLE_OFFLINE" == 1 ]]; then
    opts+=(-o Dir::Etc::sourcelist="$RIPPLE_LOCAL_LIST"
           -o Dir::Etc::sourceparts=-
           -o APT::Get::List-Cleanup=0)
  fi
  apt-get "${opts[@]}" "$@"
}

# Package names from packages.list (comments and blank lines ignored)
ripple_packages() {
  grep -Ev '^\s*(#|$)' "$RIPPLE_CONFIG_DIR/packages.list" | awk '{print $1}'
}

# fetch <url> <dest>: use the cached copy if present, otherwise download
fetch() {
  local url="$1" dest="$2"
  if [[ -s "$dest" ]]; then
    echo "    using cached $(basename "$dest")"
    return 0
  fi
  if [[ "$RIPPLE_OFFLINE" == 1 ]]; then
    echo "ERROR: offline and $dest is missing from the image payload" >&2
    return 1
  fi
  install -d "$(dirname "$dest")"
  curl -fsSL -o "$dest.part" "$url"
  mv "$dest.part" "$dest"
}

# trim <text>: without the spaces around it. (xargs would do, but it stops at
# an apostrophe, which is common in site names and comments.)
trim() {
  local s="$1"
  s="${s#"${s%%[![:space:]]*}"}"
  printf '%s' "${s%"${s##*[![:space:]]}"}"
}
