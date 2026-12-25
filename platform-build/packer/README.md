# RIPPLE — VirtualBox appliance (Packer)

Builds `ripple-ttx.ova` from Ubuntu Server 26.04 LTS (the same base as the
ISO and Pi images) using the shared scripts in
`../provision/`. Use it for testing and demos. For reimaging real hardware, use
the images in [`../images/`](../images/).

The build needs internet access. The finished VM runs fully offline.

## Requirements

- VirtualBox 7.x
- Packer 1.10+
- About 25 GB of free disk and 4 GB of free RAM

GitHub-hosted CI runners can't run VirtualBox, so the `.ova` is built locally,
not by the release workflow.

## Build

```bash
bash platform-build/load-apps.sh   # copy in the apps first
cd platform-build/packer
cp ripple.pkrvars.hcl.example ripple.auto.pkrvars.hcl   # edit passwords (git-ignored)
packer init .
packer build .
```

Output: `output-ripple-ttx/ripple-ttx.ova` plus a `.sha256`.

## Import

1. In VirtualBox, choose File → Import Appliance and select the `.ova`.
2. Change Adapter 1 from NAT to one of these:
   - **Bridged** for the exercise network.
   - **Host-only** for testing on a laptop.
3. Boot, then check `/root/ripple/credentials.txt` for the generated passwords.

> **Names:** the VM runs its own DNS (Bind9) for `*.rpl`. Point your test
> machine's DNS at the VM (or the exercise router's DHCP DNS setting), then
> open `http://ripple.rpl/`.

## Troubleshooting

- **Stuck at "Waiting for SSH":** set `headless = false` and watch the installer.
  Some SSH auth failures during the install are normal (the live installer runs
  its own sshd), and Packer keeps retrying.
- **ISO 404:** Ubuntu removes old point releases. Update `iso_url`, and `UBUNTU_AMD64_ISO_SHA256`
  in `../images/defaults.env`, to the current 26.04.x live-server ISO.
- **Changing the password:** set both `ssh_password` and `ssh_password_hash`
  (`openssl passwd -6 'new-password'`). The installer needs the hash and Packer needs the plain text.
- **Packer's HTTP server unreachable on VirtualBox 7:** add
  `["modifyvm", "{{ .Name }}", "--nat-localhostreachable1", "on"]` to `vboxmanage`.
