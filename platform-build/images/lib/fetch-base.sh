#!/usr/bin/env bash
# Download + verify the Ubuntu base image for one target and save its package
# manifest (names only) as /out/work/manifest-<target>.txt.
#   fetch-base.sh <iso-amd64|iso-arm64|pi>
set -euo pipefail
target="${1:?target}"
V="$UBUNTU_VERSION"
case "$target" in
  iso-amd64) base="$UBUNTU_AMD64_BASE"; stem="ubuntu-${V}-live-server-amd64";              file="$stem.iso" ;;
  iso-arm64) base="$UBUNTU_PORTS_BASE"; stem="ubuntu-${V}-live-server-arm64";              file="$stem.iso" ;;
  pi)        base="$UBUNTU_PORTS_BASE"; stem="ubuntu-${V}-preinstalled-server-arm64+raspi"; file="$stem.img.xz" ;;
  *) echo "unknown target $target" >&2; exit 2 ;;
esac

DL=/out/work/dl; mkdir -p "$DL"
sums="$DL/SHA256SUMS-$target"
curl -fsSL --retry 3 -o "$sums.all" "$base/SHA256SUMS"
# Ubuntu lists files as "<hash> *<name>"; keep just our line
grep -E "[ *]${file//+/\\+}\$" "$sums.all" > "$sums" || {
  echo "$file is not listed in $base/SHA256SUMS — check UBUNTU_VERSION / base URLs" >&2; exit 1; }

if (cd "$DL" && sha256sum -c --status "$sums" 2>/dev/null); then
  echo "    $file already downloaded and verified"
else
  echo "    downloading $file"
  curl -fsSL --retry 3 -o "$DL/$file" "$base/$file"
  (cd "$DL" && sha256sum -c "$sums")
fi

curl -fsSL --retry 3 -o "$DL/$stem.manifest" "$base/$stem.manifest"
awk '{ sub(/:.*/, "", $1); print $1 }' "$DL/$stem.manifest" | sort -u > "/out/work/manifest-$target.txt"
echo "    $(wc -l < "/out/work/manifest-$target.txt") packages in the $target base"
