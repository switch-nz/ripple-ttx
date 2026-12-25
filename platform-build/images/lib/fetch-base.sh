#!/usr/bin/env bash
# Download + verify the Ubuntu base image for one target and save its package
# manifest (names only) as /out/work/manifest-<target>.txt.
#   fetch-base.sh <iso-amd64|iso-arm64|pi>
set -euo pipefail
# shellcheck source=SCRIPTDIR/../../provision/config/lib/common.sh
source /src/provision/config/lib/common.sh
target="${1:?target}"
V="$UBUNTU_VERSION"
case "$target" in
  iso-amd64) base="$UBUNTU_AMD64_BASE"; stem="ubuntu-${V}-live-server-amd64";              file="$stem.iso";    sum="$UBUNTU_AMD64_ISO_SHA256" ;;
  iso-arm64) base="$UBUNTU_PORTS_BASE"; stem="ubuntu-${V}-live-server-arm64";              file="$stem.iso";    sum="$UBUNTU_ARM64_ISO_SHA256" ;;
  pi)        base="$UBUNTU_PORTS_BASE"; stem="ubuntu-${V}-preinstalled-server-arm64+raspi"; file="$stem.img.xz"; sum="$UBUNTU_PI_IMAGE_SHA256" ;;
  *) echo "unknown target $target" >&2; exit 2 ;;
esac

DL=/out/work/dl; mkdir -p "$DL"
fetch "$base/$file" "$DL/$file" "$sum" || {
  echo "If Ubuntu has a newer point release, change UBUNTU_VERSION, the base URLs and the checksums together" >&2; exit 1; }

# Only package names are taken from this, and apt checks the packages themselves
curl -fsSL --retry 3 -o "$DL/$stem.manifest" "$base/$stem.manifest"
awk '{ sub(/:.*/, "", $1); print $1 }' "$DL/$stem.manifest" | sort -u > "/out/work/manifest-$target.txt"
echo "    $(wc -l < "/out/work/manifest-$target.txt") packages in the $target base"
