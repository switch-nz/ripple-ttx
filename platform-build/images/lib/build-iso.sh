#!/usr/bin/env bash
# Remaster the official Ubuntu Server live ISO into an offline RIPPLE installer.
#   build-iso.sh <amd64|arm64>
# Boot records are copied unchanged from the original (xorriso "replay"), so the
# result boots wherever Ubuntu's ISO does: BIOS + UEFI on amd64, UEFI on arm64.
# Both use GRUB with /boot/grub/grub.cfg, so that is the only file patched.
set -euo pipefail
arch="${1:?arch}"
case "$arch" in amd64|arm64) ;; *) echo "unsupported arch $arch" >&2; exit 2 ;; esac

W="/out/work/iso-${arch}"; rm -rf "$W"; mkdir -p "$W"
S="/out/work/stage-${arch}/ripple"
iso="/out/work/dl/ubuntu-${UBUNTU_VERSION}-live-server-${arch}.iso"
out="/out/ripple-${RIPPLE_VERSION}-${arch}.iso"
[[ -s "$iso" ]] || { echo "missing $iso (run fetch-base.sh iso-$arch first)" >&2; exit 1; }

xorriso -osirrox on -indev "$iso" -extract /boot/grub/grub.cfg "$W/grub.cfg" 2>/dev/null
chmod u+w "$W/grub.cfg"

# Our entry goes first (= default). The timeout is disabled so that a machine
# left booting from the USB stick never erases its disk without a keypress.
ENTRY="menuentry \"Install RIPPLE ${RIPPLE_VERSION}  (ERASES the largest internal disk)\" {
	set gfxpayload=keep
	linux	/casper/vmlinuz autoinstall 'ds=nocloud;s=/cdrom/ripple/nocloud/' ---
	initrd	/casper/initrd
}
" awk '
  /^set timeout=/ { print "set timeout=-1"; next }
  !done && /^menuentry/ { print ENVIRON["ENTRY"]; done=1 }
  { print }
  END { if (!done) exit 1 }' "$W/grub.cfg" > "$W/grub.cfg.new" \
  || { echo "Could not patch grub.cfg (no top-level menuentry found)" >&2; exit 1; }
grep -q '^set timeout=-1' "$W/grub.cfg.new" || sed -i '1i set timeout=-1' "$W/grub.cfg.new"
mv "$W/grub.cfg.new" "$W/grub.cfg"

rm -f "$out"
if ! xorriso -indev "$iso" -outdev "$out" \
       -map "$S" /ripple \
       -map "$W/grub.cfg" /boot/grub/grub.cfg \
       -boot_image any replay \
       -padding included > "$W/xorriso.log" 2>&1; then
  tail -n 40 "$W/xorriso.log" >&2
  exit 1
fi
[[ -s "$out" ]] || { echo "xorriso did not produce $out" >&2; exit 1; }
echo "    $(basename "$out")  $(du -h "$out" | cut -f1)"
