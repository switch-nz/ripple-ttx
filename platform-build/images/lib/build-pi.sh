#!/usr/bin/env bash
# Raspberry Pi 4/5 (and CM4/400) SD-card image: Ubuntu Server preinstalled
# arm64+raspi image with the RIPPLE payload and first-boot provisioning added.
# No chroot or emulation: files are copied in; provisioning runs on the Pi.
# Needs a privileged container with /dev mounted (loop devices).
set -euo pipefail

W=/out/work/pi; rm -rf "$W"; mkdir -p "$W/root"
S=/out/work/stage-arm64/ripple
xz_in="/out/work/dl/ubuntu-${UBUNTU_VERSION}-preinstalled-server-arm64+raspi.img.xz"
img="$W/ripple.img"
out="/out/ripple-${RIPPLE_VERSION}-pi-arm64.img"
[[ -s "$xz_in" ]] || { echo "missing $xz_in (run fetch-base.sh pi first)" >&2; exit 1; }

xz -dc "$xz_in" > "$img"

# ---- grow the root partition ("writable") to fit the payload.
# cloud-init grows it to the full SD card on first boot.
truncate -s +4G "$img"   # payload incl. CTFd images; Docker unpacks them on the Pi
parted -s "$img" resizepart 2 100%

part_start() {
  parted -sm "$img" unit B print | awk -F: -v n="$1" '$1 == n { v = $2; sub(/B$/, "", v); print v }'
}
boot_off=$(part_start 1); root_off=$(part_start 2)

cleanup() {
  set +e
  umount "$W/root" 2>/dev/null
  [[ -n "${lroot:-}" ]] && losetup -d "$lroot"
}
trap cleanup EXIT

lroot=$(losetup -f --show -o "$root_off" "$img")
e2fsck -fy "$lroot" || [[ $? -le 1 ]]
resize2fs "$lroot"
mount "$lroot" "$W/root"

R="$W/root"
grep -q "VERSION_ID=\"${UBUNTU_VERSION%.*}\"" "$R/etc/os-release" \
  || { echo "Pi image is not Ubuntu ${UBUNTU_VERSION%.*}" >&2; exit 1; }

# ---- payload + first-boot service
install -d "$R/opt/ripple-installer"
cp -a "$S/." "$R/opt/ripple-installer/"
rm -rf "$R/opt/ripple-installer/nocloud"
chmod 600 "$R/opt/ripple-installer/build.env"
cp "$S/ripple-firstboot.service" "$R/etc/systemd/system/"
install -d "$R/etc/systemd/system/multi-user.target.wants"
ln -sf /etc/systemd/system/ripple-firstboot.service \
  "$R/etc/systemd/system/multi-user.target.wants/ripple-firstboot.service"

sync
cleanup
trap - EXIT

# ---- cloud-init user-data on the FAT boot partition (user, hostname, SSH).
# mtools writes into the partition directly: no vfat mount needed.
export MTOOLS_SKIP_CHECK=1
mcopy -o -i "$img@@$boot_off" /out/work/pi-user-data ::user-data

echo "    compressing"
mv "$img" "$out"
rm -f "$out.xz"
xz -T0 -6 "$out"
echo "    $(basename "$out").xz  $(du -h "$out.xz" | cut -f1)"
