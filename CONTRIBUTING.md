# Working on RIPPLE

## What's where

| Folder | What it holds |
|---|---|
| `apps/` | One folder for each app, with a README: what it does, how to run it, and how it plugs in |
| `platform-build/` | The installer and the image builders. Start with [`docs/BUILD-GUIDE.md`](platform-build/docs/BUILD-GUIDE.md) |
| `exercises/` | The list of exercises. The exercises themselves are in `apps/control-panel/src/exercises/` |
| `tests/` | The checks, and [what each one needs](tests/README.md) |
| `.github/` | Runs the checks on every pull request, and builds the images |
| `CLAUDE.md` | The rules every change follows, for people and for Claude |

| App | Folder | Address |
|---|---|---|
| Presentations | `apps/presentation/` | ripple.rpl |
| Control panel | `apps/control-panel/` | ripple.rpl/control/ |
| why, fakebook, linkup | `apps/social-sites/` | why.rpl, fakebook.rpl, linkup.rpl |
| things, the news site | `apps/news-outlet/` | things.rpl |
| CTF theme | `apps/ctf/` | ctf.rpl |
| Webmail themes | `apps/webmail/` | mail.rpl |
| VirusPartial | `apps/viruspartial/` | viruspartial.rpl |
| Company websites | `apps/wordpress-sites/` | `<name>.rpl` |

DNS, mail, file shares and CyberChef have no app folder. `platform-build/` sets them up.

## Make a change

1. Read [CLAUDE.md](CLAUDE.md). Two rules matter most: everything works with no internet, and **everything is fictional**. Never add real
   organisations, private exercises or passwords. This repository is public, and Git keeps what you push even after you delete it.
2. Edit app code in `apps/` only. `platform-build/load-apps.sh` copies it to where the installer looks.
3. Run `bash tests/check-platform.sh`, and the app's own checks from [tests/README.md](tests/README.md).
4. Open a pull request. GitHub runs every check, then installs RIPPLE on a clean machine and runs an exercise on it.

On Windows, Git doesn't record that a new script can be run, and the checks will name any that can't. In Git Bash:

```bash
git update-index --chmod=+x path/to/script.sh
```

## Build an image yourself

You need Docker, on Linux, a Mac, or Windows with WSL2:

```bash
bash platform-build/load-apps.sh
bash platform-build/images/build.sh iso-amd64      # result in build/ripple/
```

To try it in VirtualBox, make a 64-bit Ubuntu VM with 2 CPUs, 4 GB of memory and a 25 GB disk, attach the ISO, start it and choose
**Install RIPPLE**. It erases the VM's disk. Then follow the validation checklist in the build guide.

## For maintainers

- **Images:** a change to `apps/` or `platform-build/` that reaches `main` builds all the images and puts them in a draft release that only
  maintainers can see. Each image is one download, linked from the release notes for 90 days. It takes about 40 minutes.
- **Passwords:** each server makes its own when it first starts. To fix them in your images instead, set the repository secrets
  `RIPPLE_PASSWORD` and `WP_ADMIN_PASSWORD`. Anyone with the image can then find them.
- **Signing:** so that servers can tell your updates are genuine, add a signing key. See "Signing updates" in
  [`platform-build/images/README.md`](platform-build/images/README.md).
- **Versions:** the versions and checksums of everything RIPPLE downloads are in `platform-build/images/defaults.env`.
