#!/usr/bin/env bash
# Build standalone, fully offline RIPPLE installer images.
#
#   platform-build/images/build.sh [all | iso-amd64 | iso-arm64 | pi | update] ...
#
#   iso-amd64  x86-64 PCs/servers (BIOS + UEFI). Ubuntu Server autoinstall onto
#              the largest internal disk, then provisions on first boot. No network.
#   iso-arm64  ARM64 UEFI machines and VMs (Apple Silicon UTM/Parallels/Fusion,
#              Ampere, etc.). Same flow as iso-amd64.
#   pi         Raspberry Pi 4/5 SD-card image (.img.xz). Pis don't boot ISOs.
#   update     Small file that updates a running server from its control panel.
#              The same one for every kind of computer.
#
# Needs only bash + Docker on the host (Linux, macOS, or Windows WSL2).
# Output: build/ripple/ in the repo root, plus SHA256SUMS.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RIPPLE="$(dirname "$HERE")"
REPO="$(dirname "$RIPPLE")"

# Settings: defaults.env < images/ripple.env (git-ignored) < existing environment
_preset="$(export -p)"
set -a
# shellcheck source=SCRIPTDIR/defaults.env
source "$HERE/defaults.env"
# shellcheck disable=SC1091
[[ -f "$HERE/ripple.env" ]] && source "$HERE/ripple.env"
set +a
eval "$_preset" 2>/dev/null || true   # anything already exported (e.g. CI secrets) wins
unset _preset
# What updates are signed with. Taken out of the environment, so that only the two steps that sign get it
signing_key="${RIPPLE_SIGNING_KEY:-}"; unset RIPPLE_SIGNING_KEY
# shellcheck source=SCRIPTDIR/../provision/config/lib/common.sh
source "$RIPPLE/provision/config/lib/common.sh"

RIPPLE_GIT_SHA="${RIPPLE_GIT_SHA:-$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)}"
RIPPLE_VERSION="${RIPPLE_VERSION:-dev-$(date -u +%Y%m%d)-${RIPPLE_GIT_SHA}}"
OUT="${RIPPLE_OUT_DIR:-$REPO/build/ripple}"
WORK="$OUT/work"
BUILDER=ripple-builder:ubuntu-26.04
export RIPPLE_GIT_SHA RIPPLE_VERSION

targets=("$@")
if [[ ${#targets[@]} -eq 0 || "${targets[0]}" == all ]]; then
  targets=(iso-amd64 iso-arm64 pi update)
fi
for t in "${targets[@]}"; do
  case "$t" in iso-amd64|iso-arm64|pi|update) ;; *) echo "Unknown target: $t" >&2; exit 2;; esac
done

if [[ "${RIPPLE_ENABLE_CONTROL_PANEL:-1}" == 1 && "${RIPPLE_ENABLE_MAIL:-1}" != 1 ]]; then
  echo "The control panel needs mail. Turn mail on, or leave out the control panel too." >&2; exit 1
fi
command -v docker >/dev/null || { echo "Docker is required" >&2; exit 1; }
mkdir -p "$WORK"

log() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

# Env file handed to every container (raw KEY=value, as docker expects)
ENVFILE="$WORK/docker.env"
: > "$ENVFILE"
for v in RIPPLE_USER RIPPLE_PASSWORD WP_ADMIN_USER WP_ADMIN_PASSWORD WP_ADMIN_EMAIL \
         RIPPLE_TLD RIPPLE_DOMAIN MAIL_DOMAIN PARTICIPANT_SMB_USER PARTICIPANT_SMB_PASSWORD \
         ${!RIPPLE_ENABLE_@} RIPPLE_SOCIAL_SITES CTFD_USER_MODE WORDPRESS_VERSION WORDPRESS_SHA256 WP_CLI_VERSION WP_CLI_SHA256 \
         ROUNDCUBE_VERSION ROUNDCUBE_SHA256 CYBERCHEF_VERSION CYBERCHEF_COMMIT CYBERCHEF_SHA256 \
         CTFD_IMAGE CTFD_DB_IMAGE CTFD_CACHE_IMAGE UBUNTU_VERSION UBUNTU_CODENAME \
         UBUNTU_AMD64_BASE UBUNTU_PORTS_BASE UBUNTU_AMD64_ISO_SHA256 UBUNTU_ARM64_ISO_SHA256 UBUNTU_PI_IMAGE_SHA256 RIPPLE_VERSION RIPPLE_GIT_SHA; do
  printf '%s=%s\n' "$v" "${!v}" >> "$ENVFILE"
done

run_builder() {  # run_builder [--pi | --sign] <script> [args]
  local extra=(--platform linux/amd64)   # never empty: bash 3.2 calls an empty list unset
  case "$1" in
    --pi)   extra+=(--privileged -v /dev:/dev); shift ;;
    --sign) extra+=(--network none -e RIPPLE_SIGNING_KEY); local -x RIPPLE_SIGNING_KEY="$signing_key"; shift ;;
  esac
  docker run --rm "${extra[@]}" \
    --env-file "$ENVFILE" -v "$RIPPLE:/src:ro" -v "$OUT:/out" \
    "$BUILDER" bash "/src/images/lib/$1" "${@:2}"
}

ensure_arch() {  # make sure the host can run containers for this arch
  local arch="$1"
  docker run --rm --platform "linux/$arch" "$BUILDER_IMAGE" true >/dev/null 2>&1 && return 0
  log "Enabling $arch emulation (binfmt/QEMU)"
  docker run --privileged --rm "$BINFMT_IMAGE" --install "$arch"
  docker run --rm --platform "linux/$arch" "$BUILDER_IMAGE" true
}

hash16() { { sha256sum 2>/dev/null || shasum -a 256; } | cut -c1-16; }

fetch_debs() {  # fetch_debs <arch> <manifest>...  offline apt repo, cached by inputs
  local arch="$1" repo="$WORK/repo-$1" stamp; shift
  stamp="$(cd "$WORK" && cat "$RIPPLE/provision/config/packages.list" "$@" | hash16)"
  if [[ -f "$repo/.stamp" && "$(cat "$repo/.stamp")" == "$stamp" && -z "${RIPPLE_REFRESH_DEBS:-}" ]]; then
    log "Package repo ($arch) is current — reusing"
    return 0
  fi
  ensure_arch "$arch"
  log "Downloading Ubuntu packages for $arch"
  docker run --rm --platform "linux/$arch" -e ARCH="$arch" -e MANIFESTS="$*" -e STAMP="$stamp" \
    -v "$RIPPLE:/src:ro" -v "$OUT:/out" \
    "$BUILDER_IMAGE" bash /src/images/lib/fetch-debs.sh
}

log "RIPPLE $RIPPLE_VERSION on Ubuntu Server $UBUNTU_VERSION — targets: ${targets[*]}"
log "Preparing builder container"
docker build -q --platform linux/amd64 --build-arg BUILDER_IMAGE="$BUILDER_IMAGE" -t "$BUILDER" -f "$HERE/lib/Dockerfile.builder" "$HERE/lib" >/dev/null

log "Fetching payload (WP-CLI, WordPress, Roundcube)"
run_builder fetch-payload.sh

# Base images first: their package manifests decide what goes in the offline repo
for t in "${targets[@]}"; do
  [[ "$t" == update ]] && continue
  log "Fetching Ubuntu base image for $t"
  run_builder fetch-base.sh "$t"
done

# (no associative arrays: macOS still ships bash 3.2)
amd64_m=""; arm64_m=""
for t in "${targets[@]}"; do
  case "$t" in
    iso-amd64) amd64_m="$amd64_m manifest-$t.txt" ;;
    iso-arm64|pi) arm64_m="$arm64_m manifest-$t.txt" ;;
  esac
done
fetch_images() {  # fetch_images <arch>  CTFd's Docker images, saved for offline use
  local arch="$1" dir="$WORK/payload-$1" stamp
  [[ "${RIPPLE_ENABLE_CTFD:-1}" == 1 ]] || { rm -rf "$dir"; return 0; }
  stamp="$(echo "$CTFD_IMAGE $CTFD_DB_IMAGE $CTFD_CACHE_IMAGE" | hash16)"
  if [[ -s "$dir/docker-images.tar" && "$(cat "$dir/.stamp" 2>/dev/null)" == "$stamp" ]]; then
    log "CTFd images ($arch) are current — reusing"
    return 0
  fi
  log "Saving CTFd Docker images for $arch"
  mkdir -p "$dir"
  local img
  for img in "$CTFD_IMAGE" "$CTFD_DB_IMAGE" "$CTFD_CACHE_IMAGE"; do
    pull_image "$img" "linux/$arch"
  done
  # One architecture at a time: a pull for another arch replaces the local tag
  if ! docker save --platform "linux/$arch" -o "$dir/docker-images.tar" \
         "${CTFD_IMAGE%@*}" "${CTFD_DB_IMAGE%@*}" "${CTFD_CACHE_IMAGE%@*}" 2>/dev/null; then
    docker save -o "$dir/docker-images.tar" "${CTFD_IMAGE%@*}" "${CTFD_DB_IMAGE%@*}" "${CTFD_CACHE_IMAGE%@*}"
  fi
  echo "$stamp" > "$dir/.stamp"
  ls -lh "$dir/docker-images.tar"
}

for arch in amd64 arm64; do
  m="${arch}_m"; [[ -n "${!m}" ]] || continue
  fetch_images "$arch"
  # shellcheck disable=SC2086
  fetch_debs "$arch" ${!m}
  log "Staging payload for $arch"
  run_builder --sign stage.sh "$arch"
done

for t in "${targets[@]}"; do
  case "$t" in
    iso-amd64) log "Building x86-64 ISO";         run_builder build-iso.sh amd64 ;;
    iso-arm64) log "Building ARM64 ISO";          run_builder build-iso.sh arm64 ;;
    pi)        log "Building Raspberry Pi image"; run_builder --pi build-pi.sh ;;
    update)    log "Building the update file";    run_builder --sign build-update.sh /src/provision /out/work/payload/cache /out ;;
  esac
done

run_builder checksums.sh
log "Done. Images in $OUT"
ls -lh "$OUT"/ripple-* "$OUT"/SHA256SUMS 2>/dev/null || true
