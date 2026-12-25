# RIPPLE — offline installer images

Every platform runs **Ubuntu Server 26.04 LTS**, so packages, versions and
config are identical on a PC, an ARM box, a Raspberry Pi and the Packer VM.
The images reimage a machine into a working RIPPLE server **with no network
at all**. Everything is on the image: every package, WordPress, WP-CLI,
Roundcube, CyberChef, and CTFd's Docker images. What the server runs is
described in [`../docs/BUILD-GUIDE.md`](../docs/BUILD-GUIDE.md).

| File | Target | How it installs |
|---|---|---|
| `ripple-<ver>-amd64.iso` | x86-64 PCs and servers (BIOS or UEFI) | Write to USB, boot, choose **Install RIPPLE**. Ubuntu's installer runs unattended and wipes the **largest internal disk** (never the USB stick). On first boot RIPPLE provisions itself (5–15 min, progress on screen). |
| `ripple-<ver>-arm64.iso` | ARM64 UEFI machines and VMs (UTM / Parallels / VMware Fusion on Apple Silicon, Ampere, etc.) | Same as above |
| `ripple-<ver>-pi-arm64.img.xz` | Raspberry Pi 4B / 5 / CM4 / 400 | Flash to SD with Raspberry Pi Imager (*Use custom*) or Etcher. **Don't** use Imager's OS customisation; the image already sets the user, hostname and SSH. On first boot it resizes, applies its cloud-init settings, then provisions. |

**Updating a server that has RIPPLE:** use `ripple-<ver>.ripple-update`, about 110 MB and the same for all three, on the control panel's
Settings tab. It keeps everything on the server. Servers installed before this existed need the new image once.

Raspberry Pis don't boot ISOs, so the Pi gets Ubuntu's preinstalled server
image instead. Turing Pi / SOQuartz (RK3566) modules aren't covered by
Ubuntu's Pi image and would need their own target.

## Get the images

- **Easiest:** download them from the repo's **Releases** page. CI rebuilds them
  on every platform change. The release notes link to each image as one file. The
  links need a GitHub sign-in and last 90 days.
- **Build locally:** this needs only Docker. It works on Linux, macOS (Docker
  Desktop) and Windows (WSL2).

```bash
bash platform-build/load-apps.sh   # copy in the apps first
cp platform-build/images/defaults.env platform-build/images/ripple.env   # optional: edit passwords (git-ignored)
platform-build/images/build.sh              # all three
platform-build/images/build.sh iso-amd64    # or one at a time: iso-amd64 | iso-arm64 | pi | update
```

Output goes to `build/ripple/` with `SHA256SUMS`. The first build downloads
roughly 8 GB (three Ubuntu images, packages, and CTFd's Docker images for each architecture). Later builds reuse what's
cached. Set `RIPPLE_REFRESH_DEBS=1` to pull fresh security updates without any
other change.

CTFd's Docker images are pulled and saved for each architecture on the
build host. Set `RIPPLE_ENABLE_CTFD=0` to leave them out; that saves about
1 GB per image.

ARM64 packages are downloaded inside an ARM64 container. On an x86 host,
`build.sh` enables QEMU emulation automatically (the reverse applies on Apple
Silicon).

## How it works

1. **Base images** (`fetch-base.sh`): the official Ubuntu live-server ISOs and
   the Pi image are downloaded and checked against the checksums in `defaults.env`. Each
   one's published package manifest is saved.
2. **Offline repo** (`fetch-debs.sh`): a local apt repository holds two things:
   - everything in `provision/config/packages.list`, plus dependencies;
   - the **current version of every package in the base image**, except
     kernels, firmware and bootloaders.

   The target can then install RIPPLE *and* apply the security updates
   published since the image was released, all offline, with no version clashes.
3. **ISO** (`build-iso.sh`): the RIPPLE payload is added under `/ripple`, along
   with an Ubuntu autoinstall config (`/ripple/nocloud/user-data`). A GRUB
   entry is added and the boot timeout is turned off, so the machine waits
   for a keypress before it can erase anything. Boot records are copied
   unchanged.
4. **Pi** (`build-pi.sh`): the payload is copied into the image's root
   partition. Its cloud-init `user-data` (user, hostname, SSH) is replaced.
5. **First boot** (`ripple-firstboot.service`): waits for cloud-init, then:
   - updates the base and installs RIPPLE from `/opt/ripple-installer/repo`;
   - runs the same `provision/scripts/` as every other build;
   - disables itself.

   The server's screen then shows an address and the login `ripple` / `ripple`. Open it on a computer on the same
   network to run the **set-up wizard**: your own login, sector, Wi-Fi details, time zone and the file
   share password. Changing the login takes the first one off the screen.

   The console also shows **RIPPLE is ready** with the IP address. The log is
   `/var/log/ripple-firstboot.log`.

**Networking:** DHCP on any wired NIC. On the ISO installs it's set by the
autoinstall config; on the Pi, by Ubuntu's default `network-config`. For a fixed
address, use Settings in the control panel or run `sudo ripple-net static 10.10.0.1/24`. DNS for `*.rpl` follows the
address automatically.

**If provisioning fails:** read the log, fix the problem, then run
`sudo rm -f /var/lib/ripple/.provisioned && sudo systemctl restart ripple-firstboot`.

## Writing the ISO to USB

- **Windows / macOS:** balenaEtcher or Rufus (choose *DD mode* in Rufus).
- **Linux:** `sudo dd if=ripple-<ver>-amd64.iso of=/dev/sdX bs=4M status=progress conv=fsync`

## Credentials

The defaults are in `defaults.env`. Override them with `ripple.env` locally, or
with repository secrets in CI.

Left at the defaults, every server makes its own passwords when it first starts, except
the control panel's login. That's `ripple` / `ripple` until a facilitator changes it.
The server's own sign-in, for the user `ripple`, is different on every server. It's shown on the server's screen until you run
`sudo ripple-first-password --hide`. On a Raspberry Pi it's also in
`ripple-password.txt` on the SD card, which any computer can read. The rest are
in `/root/ripple/credentials.txt`.

A password you set yourself is stored in the image, so anyone who has the image
file can find it. Don't do that for images you publish. The file share password
for participants is the same everywhere until you finish the set-up wizard.

## Bumping versions

Nothing RIPPLE downloads updates by itself, so check for security fixes before each release. Every version in
`defaults.env` has a checksum beside it, and a download that doesn't match stops the build. Change both together:

- **WordPress, WP-CLI, Roundcube, CyberChef:** download the new version from the address in `lib/fetch-payload.sh`,
  run `sha256sum <file>`, and compare it with what the project publishes if it does.
- **CTFd, MariaDB, Redis, and the build tools' images:** `docker buildx imagetools inspect <name:tag>` shows the
  digest. Use the one at the top, which covers every kind of computer. `BINFMT_IMAGE` is in `.github/workflows/release.yml` too.
- **Ubuntu point release:** change `UBUNTU_VERSION`, both base URLs and the three checksums, which are in the
  `SHA256SUMS` file at each address. Also change `iso_url` in `../packer/ripple.pkr.hcl`. Ubuntu removes old point
  releases from its download servers, so an old one stops working.

Ubuntu's packages aren't in this list. They're the newest at build time, and `apt` checks Ubuntu's signature on them.

## Signing updates

Each version has a list of its files' checksums, signed with a private key. A server that has had a signed version only
installs updates signed with the same key. The check needs no internet. Without a key everything still builds, but a
server that has had a signed version refuses it.

To make the key, once, in a terminal (Git Bash on Windows):

```bash
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out ripple-signing-key.pem
gh secret set RIPPLE_SIGNING_KEY --repo switch-nz/ripple-ttx < ripple-signing-key.pem
```

Keep `ripple-signing-key.pem` in a password manager, then delete the file. Never put it in the repository or a chat.

- **If it's lost,** servers can't take another update. They need the new image, then a backup restored.
- **If someone else gets it,** they can make updates that servers accept, so replace it the same way.
- Its public half goes into every image by itself. To give it to servers set up with `install.sh` as well, save it as
  `platform-build/provision/config/update-key.pem`. The build then stops if the secret doesn't match it.
- **If you publish your own version of RIPPLE,** use your own key, and replace that file if it's there.

## Files

```
build.sh                  host entry point (Docker)
defaults.env              versions, URLs, default accounts
lib/Dockerfile.builder    build tools container (ubuntu:26.04)
lib/fetch-payload.sh      WP-CLI, WordPress, Roundcube, CyberChef, checksum-verified
lib/sign.sh               lists and signs a version's files
lib/fetch-base.sh         Ubuntu ISO / Pi image + manifest, checksum-verified
lib/fetch-debs.sh         offline apt repo (runs as the target architecture)
lib/stage.sh              assembles /ripple: payload, autoinstall, Pi user-data
lib/build-iso.sh          remasters the Ubuntu live-server ISO
lib/build-update.sh       small update file for servers that have RIPPLE
lib/build-pi.sh           Ubuntu preinstalled Pi image + payload
lib/target/               runs on the target: autoinstall, Pi user-data, firstboot
```
