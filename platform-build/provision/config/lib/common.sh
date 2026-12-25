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
  # On an update, the settings files that RIPPLE changed stay as they are, without asking
  local opts=(-o DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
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

# matches <file> <sha256>
matches() { [[ -s "$1" && -n "$2" && "$(sha256sum < "$1")" == "$2  -" ]]; }

# fetch <url> <dest> <sha256>: use the cached copy if it's the right one, otherwise download it.
# Anything that doesn't match its checksum is never used.
fetch() {
  local url="$1" dest="$2" sum="${3:-}"
  if [[ ! "$sum" =~ ^[0-9a-f]{64}$ ]]; then
    echo "ERROR: there is no checksum for $(basename "$dest"). Add it to images/defaults.env" >&2
    return 1
  fi
  if matches "$dest" "$sum"; then
    echo "    using cached $(basename "$dest")"
    return 0
  fi
  if [[ "$RIPPLE_OFFLINE" == 1 ]]; then
    echo "ERROR: offline, and $dest is missing or isn't the version RIPPLE was built with" >&2
    return 1
  fi
  echo "    fetching $(basename "$dest")"
  install -d "$(dirname "$dest")"
  # Tries again when a download fails, or stops moving for a minute
  curl -fsSL --connect-timeout 30 --speed-limit 1 --speed-time 60 --retry 3 -o "$dest.part" "$url"
  if ! matches "$dest.part" "$sum"; then
    echo "ERROR: $url isn't the file it should be, so it wasn't used." >&2
    echo "       checksum expected: $sum" >&2
    echo "       checksum received: $(sha256sum < "$dest.part" | cut -c1-64)" >&2
    rm -f "$dest.part"
    return 1
  fi
  mv "$dest.part" "$dest"
}

# pull_image <name:tag@sha256:...> [platform]: downloads a Docker image, which Docker checks
# against that checksum, and gives it its plain name
pull_image() {
  local plain="${1%@*}"
  if [[ ! "$1" =~ @sha256:[0-9a-f]{64}$ ]]; then
    echo "ERROR: there is no checksum for the Docker image $1. Add it to images/defaults.env" >&2
    return 1
  fi
  docker pull -q ${2:+--platform "$2"} "${plain%:*}@${1#*@}"
  docker tag "${plain%:*}@${1#*@}" "$plain"
}

# trim <text>: without the spaces around it. (xargs would do, but it stops at
# an apostrophe, which is common in site names and comments.)
trim() {
  local s="$1"
  s="${s#"${s%%[![:space:]]*}"}"
  printf '%s' "${s%"${s##*[![:space:]]}"}"
}

# ---- components

# ripple_on <COMPONENT>: is it switched on? (RIPPLE_ENABLE_<COMPONENT>, on unless 0)
ripple_on() { local v="RIPPLE_ENABLE_$1"; [[ "${!v:-1}" == 1 ]]; }

# ripple_has <COMPONENT>: is it on this server already?
ripple_has() {
  case "$1" in
    MAIL)          [[ -f /etc/dovecot/dovecot.conf.dist ]] ;;
    SHARES)        [[ -f /etc/ripple/shares.list ]] ;;
    PRESENTATION)  [[ -f /opt/ripple/slidesynq/.ripple-installed ]] ;;
    CONTROL_PANEL) [[ -f /opt/ripple/control-panel/.ripple-installed ]] ;;
    *) return 2 ;;
  esac
}

# The control panel sends injects and creates accounts by email
check_components() {
  if ripple_on CONTROL_PANEL && ! ripple_on MAIL; then
    echo "The control panel needs mail. Turn mail on, or leave out the control panel too." >&2
    return 1
  fi
}

# installer_settings: what the scripts need to know, to run them again later. Kept in build.env
installer_settings() {
  local v
  # By their plain names, because images loaded from a file don't keep their checksums
  local CTFD_IMAGE="${CTFD_IMAGE%@*}" CTFD_DB_IMAGE="${CTFD_DB_IMAGE%@*}" CTFD_CACHE_IMAGE="${CTFD_CACHE_IMAGE%@*}"
  for v in RIPPLE_TLD RIPPLE_DOMAIN MAIL_DOMAIN WP_ADMIN_USER WP_ADMIN_PASSWORD WP_ADMIN_EMAIL \
           PARTICIPANT_SMB_USER PARTICIPANT_SMB_PASSWORD ${!RIPPLE_ENABLE_@} RIPPLE_SOCIAL_SITES CTFD_USER_MODE RIPPLE_USER \
           WORDPRESS_VERSION WORDPRESS_SHA256 WP_CLI_VERSION WP_CLI_SHA256 ROUNDCUBE_VERSION ROUNDCUBE_SHA256 \
           CYBERCHEF_VERSION CYBERCHEF_COMMIT CYBERCHEF_SHA256 CTFD_IMAGE CTFD_DB_IMAGE CTFD_CACHE_IMAGE \
           RIPPLE_VERSION RIPPLE_GIT_SHA; do
    printf '%s=%q\n' "$v" "${!v}"
  done
}

# ---- passwords

CREDS=/root/ripple/credentials.txt

# new_password: random, and easy enough to read out and type
new_password() { openssl rand -hex 8 | sed -E 's/(.{4})(.{4})(.{4})(.{4})/\1-\2-\3-\4/'; }

# credential <label> <text>: records "<label>: <text>", replacing an earlier line with that label
credential() {
  local tmp
  install -d -m 0700 "$(dirname "$CREDS")"
  tmp="$(mktemp "$CREDS.XXXXXX")"
  if [[ -f "$CREDS" ]]; then awk -v l="$1: " 'index($0, l) != 1' "$CREDS" > "$tmp"; fi
  printf '%s: %s\n' "$1" "$2" >> "$tmp"
  mv "$tmp" "$CREDS"   # mktemp made it readable by root only
}

# ---- social sites

# social_signup: opens or closes sign-up on the social sites, as chosen in the control panel.
# Their reset opens it, so this runs again after one.
social_signup() {
  local db value=1
  [[ -f /etc/ripple/social-signup ]] || return 0
  if [[ "$(cat /etc/ripple/social-signup)" == closed ]]; then value=0; fi
  for db in $(mariadb -N -e 'SHOW DATABASES' | grep -E '^(why|fakebook|linkup)_db$'); do
    mariadb -e "UPDATE \`$db\`.settings SET \`value\` = '$value' WHERE \`key\` = 'registration_open'"
  done
}
