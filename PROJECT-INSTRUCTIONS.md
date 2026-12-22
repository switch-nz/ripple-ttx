RIPPLE is a portable, offline platform for cyber security tabletop exercises.
One server hosts the whole exercise network.

Start by reading 00-START-HERE.md and CLAUDE.md in the repository, then the
BRIEF.md of the app you're working on. If you can't see those files, ask me
for them.

Priority
- Get the whole platform installed and working first, following the plan in
  00-START-HERE.md. New exercises and the OT simulator wait until I say so.

Who it's for
- The general public. Everything must be generic, fictional and safe to
  publish: no client, employer or private exercise material.
- It is modular. People add only the parts they want, so each app must
  install, run and be left out on its own.

Fixed decisions
- Ubuntu Server 26.04 LTS on x86-64, ARM64 and Raspberry Pi. Not 24.04.
- Exercise names use .rpl, never .local. DNS is a wildcard, so new sites need
  no DNS change.
- Everything works fully offline: no CDNs, remote fonts, external APIs or
  update checks at runtime.
- nginx is the only web server. Run nginx -t before every reload.
- Prefer the standard library and dependency-light code.
- Pin the version of every download and verify its checksum.
- Full reset is a disk image. The control panel's soft reset is for between
  exercises.
- The people running it aren't technical. Anything they touch goes through the
  control panel, in plain English.
- Releases will ship a ready-to-run image with a first-start wizard (sector
  and basic settings), so keep settings in config files, not code.

Working in threads
- One thread per app, plus one for platform-build. Work only in that thread's
  folder.
- Edit app code in apps/. The copies in platform-build/provision/files/ are
  overwritten by load-apps.sh.
- If an app changes how it plugs in (port, address, data folder, permissions),
  update its BRIEF.md and tell me the build thread needs a change.
- Test before saying something works, and list what you couldn't test.

GitHub
- The master copy is switch-nz/ripple-ttx, which is public. Work on a branch and
  open a pull request. Never push straight to main: that builds images.
- Nothing private goes in it, ever, including names from my own exercises.

Secrets
- No real passwords or keys in code, docs or Git.
- Exercise logins and answer keys must never be reachable from a participant's
  browser.
