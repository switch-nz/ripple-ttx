# Putting RIPPLE on GitHub

Once this is set up, GitHub checks every change and builds the installer images for you.

| Workflow | Runs when | What it does |
|---|---|---|
| **Checks** | You open a pull request | Tests scripts, settings and the apps, then installs the platform on a clean Ubuntu 26.04 machine and runs a whole exercise on it |
| **Release** | A change to `apps/` or `platform-build/` reaches `main`, or you start it by hand | Runs the checks, builds the x86-64 ISO, ARM64 ISO and Raspberry Pi image, and puts them in a **draft** release only you can see |

## 1. Install the tools
- **Git:** Git for Windows, or `xcode-select --install` on a Mac.
- **GitHub CLI:** https://cli.github.com

## 2. Get the code
The repository is https://github.com/switch-nz/ripple-ttx. It is **public**, so never put private exercise material in it. Git keeps
everything ever pushed, even after you delete it.

```bash
gh auth login
gh repo clone switch-nz/ripple-ttx
cd ripple-ttx
```

On Windows, Git doesn't record which new scripts are executable, and the checks will name any that aren't. In Git Bash:

```bash
git ls-files '*.sh' 'platform-build/provision/config/bin/*' | xargs git update-index --chmod=+x
git commit -m "Mark scripts as executable"
```

## 3. Set the passwords for your images (optional)

```bash
gh secret set RIPPLE_PASSWORD        # sign-in for the "ripple" user
gh secret set WP_ADMIN_PASSWORD      # WordPress admin on every site
```

Without these, each server makes its own when it first starts. The sign-in for `ripple` appears on the server's screen, and on a
Raspberry Pi also in `ripple-password.txt` on the SD card. The rest are in `/root/ripple/credentials.txt`.

**So that servers can tell your updates are genuine,** also add a signing key: see "Signing updates" in `../images/README.md`.

## 4. Watch the first build

Merging a pull request that changes the platform starts Release. To follow it:

```bash
gh run watch
gh release list
```

ISO files are bigger than GitHub allows for one file, so they come in parts. The release notes give the command to join them.

## 5. Everyday changes

```bash
git switch -c my-change
# edit files
git commit -am "What changed"
git push -u origin my-change
gh pr create --fill         # Checks run
gh pr merge --squash        # Release builds new images
```

## Building images yourself (optional)
On Linux, a Mac, or Windows with WSL2, with Docker:

```bash
bash platform-build/load-apps.sh
bash platform-build/images/build.sh iso-amd64      # result in build/ripple/
```

**To test an ISO in VirtualBox:** make a 64-bit Ubuntu VM with 2 CPUs, 4 GB of memory and a 25 GB disk, attach the ISO, start it and choose
**Install RIPPLE**. It erases the VM's disk. Then follow the validation checklist in `BUILD-GUIDE.md`.

## Good to know
- A release takes a long time to build, especially ARM64.
- Delete old drafts with `gh release delete <name> --cleanup-tag`.
- Version numbers and checksums for everything RIPPLE downloads are in `platform-build/images/defaults.env`. The VirtualBox build also has some in
  `platform-build/packer/ripple.pkr.hcl`.
