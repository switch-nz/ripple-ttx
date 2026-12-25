# RIPPLE

RIPPLE is a portable, offline cyber security tabletop exercise (TTX) platform
on Ubuntu Server 26.04 LTS. One server runs the whole exercise network:

- **DNS** (Bind9) for every `.rpl` name
- **SlideSynq** live presentations and the facilitator **control panel**
- **Webmail** (Postfix + Dovecot + Roundcube)
- **CTFd**, **CyberChef** and **WordPress** exercise sites
- **Social and news simulations** (why, fakebook, linkup, things)
- **Samba** inject shares

It all runs with no internet connection. **Full description:
[`docs/BUILD-GUIDE.md`](docs/BUILD-GUIDE.md).**

## Ways to get a RIPPLE server

| You want | Use | Where |
|---|---|---|
| Reimage a PC or server, offline | **x86-64 ISO** → USB stick → boot → *Install RIPPLE* | [`images/`](images/) / GitHub Releases |
| Reimage an ARM64 UEFI box, or a VM on an Apple Silicon Mac | **ARM64 ISO** | [`images/`](images/) / GitHub Releases |
| Reimage a Raspberry Pi 4/5 | **Pi image** (`.img.xz`) → SD card | [`images/`](images/) / GitHub Releases |
| Install on a server already running Ubuntu 26.04 | **`sudo provision/install.sh`** | [`docs/BUILD-GUIDE.md`](docs/BUILD-GUIDE.md) |
| A VirtualBox appliance for testing or demos | **Packer → `.ova`** | [`packer/`](packer/) |

All of these run the same provisioning scripts in [`provision/`](provision/),
so they produce the same platform.

## Changing the platform

App code lives in `../apps/`. Run `load-apps.sh` before every build, so the installer gets the current version. On GitHub this happens
automatically: a change that reaches `main` builds new images as a draft release. See [CONTRIBUTING.md](../CONTRIBUTING.md).

| To… | Edit |
|---|---|
| Change an app | `../apps/<app>/`, then run `load-apps.sh` |
| Add a WordPress site | `provision/config/sites.list` (`domain\|Title`) |
| Add or change mailboxes | `provision/config/mail-users.list` (`email\|password\|Name`) |
| Add an Ubuntu package | `provision/config/packages.list` (it goes into the offline repo automatically) |
| Add or change file shares | `provision/config/shares.list` (`name\|path\|ro or rw\|comment`) |
| Leave components out | `install.sh --without ctf,shares`, or `images/defaults.env` for images. See section 3a of the build guide |
| Change versions | `images/defaults.env` |
| Change install behaviour | `provision/scripts/NN-*.sh` (run in order on every build type) |

## Layout

```
provision/    shared: scripts/ (run in order), config/ (lists, helpers), files/
images/       offline image builder (Docker) → ISO x86-64, ISO ARM64, Pi .img.xz
packer/       VirtualBox .ova build
docs/         BUILD-GUIDE.md — installing, networking and what the server runs
```

## On a running RIPPLE server

| Command | What it does |
|---|---|
| `sudo ripple-wp-site <name>.rpl "<Title>"` | Add a WordPress site (works offline; no DNS change needed). It starts empty unless `apps/wordpress-sites/content` has a folder for it |
| `sudo ripple-mail-sync` | Re-apply the mailbox lists (keeps existing mail) |
| `sudo ripple-net static 10.10.0.1/24` | Give the server a fixed address (`ripple-net dhcp` to undo) |
| `sudo ripple-dns-sync --force` | Re-point `*.rpl` at this server now |
| `sudo ripple-install-app <slidesynq\|control-panel> <dir>` | Install or update an app |

- **Passwords:** every generated password, including the SlideSynq presenter
  link, is in `/root/ripple/credentials.txt`.
- **Release:** the release version is in `/etc/ripple/release`.
