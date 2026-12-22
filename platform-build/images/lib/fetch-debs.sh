#!/usr/bin/env bash
# Runs inside ubuntu:26.04 for the TARGET architecture (native or QEMU).
# Builds a flat apt repo holding:
#   1. every package RIPPLE needs (packages.list + dependencies), and
#   2. the current version of every package in the target's base image
#      (from the Ubuntu manifests), minus kernels/firmware/bootloaders,
# so an offline target can install RIPPLE *and* bring its base up to date
# without version skew between the two.
#
#   env: ARCH=<amd64|arm64>  MANIFESTS="manifest-iso-arm64.txt manifest-pi.txt"
set -euo pipefail
: "${ARCH:?}"
out="/out/work/repo-${ARCH}"
rm -rf "$out"; mkdir -p "$out/partial"
export DEBIAN_FRONTEND=noninteractive
APT=(-o APT::Sandbox::User=root -qq)

# Not refreshed offline: large, hardware-specific, and the kernel/bootloader
# that the image booted with is the one that's known to work.
EXCLUDE='^(linux-.*|linux|.*-firmware|.*firmware-.*|grub-.*|grub2-.*|shim|shim-signed|mokutil|u-boot-.*|flash-kernel|snapd|ubuntu-raspi-settings.*|pi-bluetooth)$'

apt-get "${APT[@]}" update
mapfile -t pkgs < <(grep -Ev '^\s*(#|$)' /src/provision/config/packages.list | awk '{print $1}')

# 1) RIPPLE packages + everything they pull in on top of a minimal Ubuntu
apt-get "${APT[@]}" install -y --download-only --no-install-recommends \
  -o Dir::Cache::archives="$out" "${pkgs[@]}"

# 2) Refresh set: target base manifests + this container's own base
cd "$out"
apt-cache pkgnames | sort -u > /tmp/available
{
  for m in ${MANIFESTS:-}; do cat "/out/work/$m"; done
  dpkg-query -W -f='${Package}\n'
} | sort -u | grep -Ev "$EXCLUDE" | comm -12 - /tmp/available > /tmp/refresh
echo "    refreshing $(wc -l < /tmp/refresh) base packages"
# in chunks, so one oddity doesn't sink the whole download
xargs -a /tmp/refresh -n 200 apt-get "${APT[@]}" download

rm -rf "$out/partial" "$out/lock"

# 3) Index it (tools installed only now so they don't hide dependencies above)
apt-get "${APT[@]}" install -y --no-install-recommends dpkg-dev apt-utils >/dev/null
dpkg-scanpackages --multiversion . /dev/null > Packages 2>/dev/null
gzip -9kf Packages
apt-ftparchive release . > Release
# Marks it complete for build.sh. Written here, because only root can write to this folder.
echo "${STAMP:-}" > .stamp

echo "    $(find . -name '*.deb' | wc -l) packages, $(du -sh . | cut -f1) for ${ARCH}"
