# RIPPLE — Build Guide

RIPPLE is a portable, offline cyber security exercise platform. One Ubuntu
Server 26.04 LTS box serves the whole exercise network. It has DNS, web
sites, webmail, a presentation system, a CTF, CyberChef, social and news
simulations and file shares, with no internet connection needed.

This guide describes the platform as the repository builds it. Every section
names the script that does the work, so the guide and the build can't drift
apart. To change behaviour, edit the script or list named in that section;
the next release image picks it up.

> **App code lives in `../../apps/`.** Run `platform-build/load-apps.sh` before building so the
> installer picks up the current version of each app.

---

## 1 — The platform at a glance

```
            Wi-Fi AP / switch  (DHCP hands out the RIPPLE server as DNS)
                              │
                 participant devices (any OS)
                              │
  ┌──────────────────────── RIPPLE server (Ubuntu Server 26.04) ─────────────────────────┐
  │ Bind9 :53     *.rpl → this server (wildcard; follows DHCP or static IP)               │
  │ nginx :80     one front door for every name below                                     │
  │   ripple.rpl            SlideSynq (Node.js, 127.0.0.1:8080) + /control/ panel (:8090) │
  │   mail.rpl              Roundcube 1.7 (PHP 8.5)                                       │
  │   ctf.rpl               CTFd 3.8 in Docker (127.0.0.1:8000, MariaDB + Redis)          │
  │   cyberchef.rpl         CyberChef (static)                                            │
  │   why/fakebook/linkup/things.rpl   social & news apps (PHP, when code is added)       │
  │   <site>.rpl            WordPress sites from sites.list (one per sector, …)            │
  │ Postfix :25/587 + Dovecot 2.4 :143/110   virtual mailboxes, any number of .rpl domains│
  │ Samba :445    \\ripple.rpl\injects (read-only) and \\ripple.rpl\team (read-write)      │
  │ MariaDB       one database per WordPress site / social app                            │
  │ ufw           only the ports above (+ SSH)                                            │
  └───────────────────────────────────────────────────────────────────────────────────────┘
```

| Name (always type `http://` in front) | Service |
|---|---|
| `http://ripple.rpl/audience` | SlideSynq audience view (`/presenter?key=…` for the speaker) |
| `http://ripple.rpl/control/` | Facilitator control panel. It starts as `ripple` / `ripple` |
| `http://mail.rpl/` | Webmail. Log in with the **full** address, e.g. `comms@ripple.rpl` |
| `http://ctf.rpl/` | CTFd. Its administrator is in `credentials.txt` |
| `http://cyberchef.rpl/` | CyberChef |
| `http://why.rpl/` … `things.rpl` | Social and news simulations |
| `http://team.rpl/` | Team sheets, each opened with its team's code. The facilitator turns them on |
| `http://<site>.rpl/` | Each WordPress site in `sites.list` |
| `\\ripple.rpl\injects`, `\\ripple.rpl\team` | File shares (participant account) |
| `http://blue.<an organisation's site>.rpl/`, `\\ripple.rpl\blue`, `\\ripple.rpl\blue-injects` | The same things for a team called Blue, if you add teams in the control panel |

**Why `.rpl` and not `.local`:** `.local` is reserved for multicast DNS, so
Windows, macOS and phones often never ask your DNS server about it. `.rpl` is
answered by the RIPPLE server like any other name.

**Why `http://` every time:** browsers don't recognise `.rpl` as a web address
ending, so typing a bare `ctf.rpl` can turn into a search. Put full links in
injects, slides and QR codes.

---

## 2 — Before you start

- **Hardware:**
  - any x86-64 PC or server;
  - a Raspberry Pi 4B, 5, CM4 or 400;
  - or a VM.

  CTFd with its database and cache is the heaviest part. On a 2 GB Pi, consider
  turning it off (`RIPPLE_ENABLE_CTFD=0`, [§4.9](#49--ctfd-60-ctfdsh)).
- **Network:** a Wi-Fi router or switch for the exercise. Configure its DHCP to
  hand out **the RIPPLE server's address as the DNS server**. That one setting
  is what makes every `.rpl` name work on participant devices.
- **Server address:** give the server a fixed address, either a DHCP
  reservation on the router (the control panel has steps for it, under
  Settings) or `sudo ripple-net static 10.10.0.1/24`
  ([§4.3](#43--dns-15-dnssh)). DNS follows the address either way.

---

## 3 — Three ways to build

| Way | Use it for | How |
|---|---|---|
| **Offline image** (recommended) | Reimaging real hardware, air-gapped | Download from GitHub Releases, or `platform-build/images/build.sh`; see [`images/README.md`](../images/README.md) |
| **Install on an existing server** | A machine already running Ubuntu Server 26.04 with internet | `sudo platform-build/provision/install.sh` |
| **VirtualBox VM** | Testing and demos | [`packer/README.md`](../packer/README.md) |

All three run the same numbered scripts in `provision/scripts/`, in order,
with the same settings from `images/defaults.env`. Override them in
`images/ripple.env`, which git ignores. In CI, repository secrets override them.

### 3a — Choosing components

Everything is installed unless you say otherwise. The components are `wordpress`, `mail`, `presentation`, `social`,
`viruspartial`, `ctf`, `cyberchef`, `shares`, `control-panel` and `firewall`. DNS and the web server are always there.

```bash
sudo platform-build/provision/install.sh --without ctf,shares    # everything but these
sudo platform-build/provision/install.sh --only mail,social      # just these
sudo platform-build/provision/install.sh ctf                     # add one later
```

- The control panel needs mail, because it sends injects and creates accounts by email.
- For images, or to make a choice permanent, set the `RIPPLE_ENABLE_...` lines in `images/ripple.env` to 1 or 0.
- To install only some of the social and news sites, set `RIPPLE_SOCIAL_SITES=why,things` there.
- Adding a component updates the landing page, the firewall and the control panel's lists.
- Leaving out a component that's already installed doesn't remove it.

---

## 4 — What each step does

### 4.1 — Base system (`00-base.sh`)
- Installs everything in `provision/config/packages.list`. On images this comes
  from a local, offline apt repository built from the same Ubuntu release. That
  repository also brings the base system up to date, so a freshly imaged box
  gets security updates with no internet.
- Creates `/etc/ripple/` (settings and lists), `/root/ripple/credentials.txt`
  (every generated password, root-only) and the `ripple-*` helper commands in
  `/usr/local/sbin/`.
- To add a package, add it to `packages.list`. It's then included in the
  offline repository automatically.

### 4.2 — Web front door (`10-web.sh`)
- nginx on :80 and PHP-FPM, whose version is detected at build time (8.5 on 26.04).
- nginx listens on IPv6 only if the kernel has it. A box with IPv6 disabled
  would otherwise refuse to start nginx.
- `nginx.conf` settings are only added if the packaged file doesn't already
  set them, because a duplicate setting stops nginx.
- Any name without its own site shows the RIPPLE landing page, which links
  every service.

### 4.3 — DNS (`15-dns.sh`)
- Bind9 is authoritative for `rpl` (`RIPPLE_TLD`). It has a **wildcard**:
  `anything.rpl`, at any depth, points at the server, and an MX record sends
  mail for every `.rpl` domain to `mail.rpl`. New sites and mail domains need
  **no DNS change**.
- `ripple-dns-sync` rewrites the zone with the server's current address at
  boot and every 2 minutes, and only reloads when the address has changed.
  To pin an address, set `RIPPLE_IP=` in `/etc/ripple/ripple.env`.
- For an extra record, such as a second machine on the exercise network,
  add a line to `/etc/ripple/dns-extra.zone`, e.g. `scada IN A 10.10.0.50`.
  The next sync includes it.
- **Static address:** `sudo ripple-net static 10.10.0.1/24 [gateway]`.
  `sudo ripple-net dhcp` goes back to DHCP. It sets the other netplan files
  aside, so only one setting applies to the network card.
- **From the control panel:** Settings can fix the address too. It uses
  `ripple-net try`, which puts the old settings back after 5 minutes, or at the
  next start, unless a facilitator reaches the panel at the new address and
  keeps it.
- The server resolves `.rpl` through its own Bind9 too, via a
  `systemd-resolved` setting. Recursion is allowed for the local network
  only, and DNSSEC validation is off (an offline network can't reach the
  trust anchors).

### 4.4 — WordPress sites (`20-wordpress.sh`)
- One site per line of `provision/config/sites.list` (`domain|Title`). The control panel makes the ones
  an exercise uses when it's chosen, and deletes them when it changes. Sites with no content of their
  own are made at once, and stay. Without the control panel, all of them are. `ripple-wp-content` gives
  it a look and pages from `apps/wordpress-sites/content`. Each
  gets `/var/www/html/<domain>`, its own database and user, offline
  hardening (no update checks, no outbound HTTP) and working permalinks.
- Add a site on a running server with `sudo ripple-wp-site cert2.rpl "Title"`.
  It installs offline from the cached WordPress package.
- **Defacement or outage:** drop an `index.html` into the site's folder. It's
  served ahead of WordPress. Delete the file to restore the site.
- These names are reserved, and CI rejects them in `sites.list`: `ripple`,
  `mail`, `webmail`, `ctf`, `cyberchef`, `why`, `fakebook`, `linkup`, `things`,
  `viruspartial`, `team`, `teams`.

### 4.5 — Mail (`30-mail.sh`)
- Postfix + Dovecot 2.4, with the new 2.4 config format written in full.
  Mailboxes come from `provision/config/mail-users.list` (`email|password|Name`).
- **Every domain in that list is hosted automatically.** The default is
  only the facilitator's, at `ripple.rpl`. The control panel makes the rest to suit the exercise.
  The password `generate` becomes a different one on each server, recorded in
  `credentials.txt`. On a running server, edit `/etc/ripple/mail-users.list`,
  then run `sudo ripple-mail-sync`; existing mail is kept.
- The control panel adds participants through its own list,
  `/etc/ripple/participants.list`, so the two never overwrite each other. If an
  address is in both, the panel's wins.
- Replies to an exercise's personas go to `facilitator@ripple.rpl`.

| Port | What | Login |
|---|---|---|
| 25 | SMTP, used by webmail and inject scripts | none (local domains only) |
| 587 | Submission, for mail clients | required (mailbox address + password) |
| 143 / 110 | IMAP / POP3 | mailbox address + password |

- Mail to an address that doesn't exist is refused straight away instead of
  bounced later. Mail to any domain not hosted here fails at once, so nothing
  waits in a queue for an internet connection that never comes.
- There's no TLS: this is a closed exercise network.

### 4.6 — Webmail (`40-roundcube.sh`)
- Roundcube 1.7.7 at `mail.rpl` (1.6 doesn't support PHP 8.5), using SQLite.
  Users log in with their full address.
- Custom skins, such as the Outlook- and Gmail-style themes, go in
  `provision/files/roundcube-skins/<skin>/`. They must suit Roundcube 1.7.

### 4.7 — Presentation system (`50-ripple-apps.sh`) and control panel (`80-control-panel.sh`)

**The presentation system** (RIPPLE v2.0, still installed under its old name, SlideSynq) goes in `provision/files/slidesynq/`, copied there by `load-apps.sh`.
- It runs as a service (`ripple-slidesynq`) on 127.0.0.1:8080 behind
  `ripple.rpl`, with WebSockets proxied. Its data lives in
  `/var/lib/ripple/slidesynq`.
- The presenter password is generated per server and recorded with a
  ready-made link in `credentials.txt`. It's set by `SLIDESYNQ_KEY` in
  `/etc/ripple/slidesynq.env`.
- The code is kept in `apps/presentation/app/`. After changing it, run
  `platform-build/load-apps.sh` to copy it here.

**The control panel** is served at `ripple.rpl/control/` from 127.0.0.1:8090.
- **It runs as root by design**, because it creates mail accounts, changes
  websites and resets the platform. Anyone with its login controls the
  server, so give it to facilitators only.
- Every new server starts with the username `ripple` and password `ripple`. Change
  them before participants join the network: the set-up wizard asks, and so does a
  reminder at the top of the panel until it's done. It's also on the Settings tab.
- `ripple-panel-setup` writes its first settings to
  `/var/lib/ripple/control-panel/`, where exercise packs also live. Settings
  you change are kept when it's updated.

**Teams:** adding teams in the control panel gives each its own organisation's websites,
mail domain, file shares and an account on the social sites, which everyone shares, on this server.
- `ripple-teams` makes them and takes them away. The WordPress copies are in `/var/www/html/<team>.<site>`, the
  files in `/srv/ripple/shares/teams/<team>/`, and each copy has a database whose name starts with `team_`. The shares are listed in `/etc/samba/ripple-teams.conf`.
- Don't edit any of those by hand, because the next change of teams or exercise may replace them.
- Each team's login is recorded in `credentials.txt`.

**The set-up wizard** opens the first time someone signs in to the control panel on a new server. It asks for a new facilitator
login, the sector, the kind of incident, a name, the Wi-Fi details, the time zone and the file share password.
- On an image, the server's screen shows the address and first login. The address works before DNS does.
- `ripple-setup-apply` makes the server changes. The rest is in the control panel's settings.
- To run it again, open Settings and choose **Run set-up again**.

**Backups and updates** are on the control panel's Settings tab, and `ripple-care` does the work. It needs no internet.
- A backup is one `.ripple-backup` file with everything people set up or wrote. It isn't tied to a server, so it's also how to move to a new one. It has passwords in it.
- An update comes from a small `.ripple-update` file, or from the new version's installer on a USB stick, which also brings Ubuntu's updates. Both run the numbered steps
  again with this server's own choices, from `/opt/ripple-installer/build.env`.
- Every version has a signed list of its files. `ripple-care` checks the copy it made against that list, with the key in `/usr/local/lib/ripple/update-key.pem`, before anything
  changes. A server gets the key with its first signed version, and until then it installs updates it can't check. To let a test server do that again, delete the key.
- Both make a backup first. If they fail, the server goes back by itself. If the power goes off, `ripple-care-resume` finishes the job at the next start.
- The log is `journalctl -u ripple-care -u ripple-care-resume`. Backups are in `/var/lib/ripple/backups`.
- So every numbered step has to be safe to run again on a server in use, and must bring older data up to date itself.

**Either app** starts from an executable `start.sh` or a Node.js
`package.json`. To install or update one on a running server, run
`sudo ripple-install-app <slidesynq|control-panel> <folder>`.

### 4.8 — Social and news sites (`55-social.sh`)

why, fakebook, linkup and things are each a PHP app with an `api.php` front
controller. Their code goes in `provision/files/social/<app>/`. Apps with no
folder there are skipped.

For each app that's present, the script:
- creates its database and the shared `social_apps` user;
- copies the code to `/var/www/<app>`;
- runs `setup.php` as `www-data`;
- adds `<app>.rpl`. nginx only ever runs `api.php`, and the database login
  reaches the app as `DB_USER` / `DB_PASS`, so `config.php` needs no edits.

The administrator and demo account passwords are generated per server and
recorded in `credentials.txt`. Between exercises, the control panel's reset runs
`ripple-social-reset`, which puts why, fakebook, linkup and the news site back to
their starting posts and stories. Stories written on the news site itself go too.
During an exercise, the control panel posts through `ripple-social`.

### 4.8a — VirusPartial (`57-viruspartial.sh`)
- A pretend file checker at `viruspartial.rpl`, with prepared results. Static files only, in
  `/var/www/html/viruspartial.rpl/`. Skipped if its code isn't present.
- To add a result to a running server, copy its files into that folder's `results/`.
  See `apps/viruspartial/README.md`.

### 4.9 — CTFd (`60-ctfd.sh`)
- CTFd 3.8.9, MariaDB and Redis via Docker Compose, managed by the
  `ripple-ctfd` service. Images ship inside the offline images, so no
  registry is needed. Data lives in `/var/lib/ripple/ctfd/` and secrets in
  `/opt/ripple/ctfd/.env`.
- CTFd is bound to **127.0.0.1 only**. Ports that Docker publishes skip the
  firewall, so nothing CTFd-related is exposed on the network except through
  nginx at `ctf.rpl`.
- The installer completes CTFd's setup before the site can be reached, because
  whoever opens a new CTFd first becomes its administrator. The password is in
  `credentials.txt`. Sign in at `http://ctf.rpl/login`; the name and everything
  else can be changed under Admin Panel > Config. `CTFD_USER_MODE` in
  `images/defaults.env` picks `teams` or `users`.
- Between exercises, the control panel's reset runs `ripple-ctf-reset`, which
  clears the scores and keeps the challenges, accounts and teams. To start with
  new accounts, delete the old ones in CTFd under Admin Panel > Users and Teams.
- To leave CTFd out (smaller images, less RAM), set `RIPPLE_ENABLE_CTFD=0`.

### 4.10 — CyberChef (`65-cyberchef.sh`)
- The pinned CyberChef release (`CYBERCHEF_VERSION`), unpacked to
  `/var/www/cyberchef` and served at `cyberchef.rpl`. It's fully offline.

### 4.11 — File shares (`70-shares.sh`)
- Samba shares from `provision/config/shares.list` (`name|path|ro or rw|comment`).
  The defaults are `injects` (participants read only) and `team`
  (participants read/write).
- Participants sign in as `PARTICIPANT_SMB_USER` / `PARTICIPANT_SMB_PASSWORD`, until the set-up wizard changes the
  password. That one is kept in `/etc/ripple/share-password`.
  **Guest access is deliberately off:** Windows 11 refuses guest SMB, so a
  guest share would silently fail on current Windows clients.
- Facilitators write through the `ripple-share` group. The installer's admin
  account and the control panel are in it. Files participants create are
  group-owned, so facilitators can always manage them.
- On Windows, open `\\ripple.rpl\injects`. On macOS, use Finder → Go →
  Connect to Server → `smb://ripple.rpl/injects`.

### 4.12 — Firewall (`85-firewall.sh`)
- ufw allows only 22 (SSH, opened first so enabling the firewall can't lock
  you out), 53, 80, and if they're installed, mail (25, 587, 110, 143) and file
  shares (445). Everything else incoming is
  denied.
- To leave the firewall off, set `RIPPLE_ENABLE_FIREWALL=0`.

---

## 5 — Running an exercise

**Participant sheet:**
- the Wi-Fi name and password (from the control panel's Settings. Set your router to match);
- `http://ripple.rpl/audience`, `http://mail.rpl/` (with their mailbox
  address and password), and any other `http://….rpl/` links they need;
- the share path and participant login.

**Facilitator:**
- Everything generated is in `/root/ripple/credentials.txt`.
- The SlideSynq presenter link is in there too.
- Run the exercise from `http://ripple.rpl/control/`: choose an
  exercise, check the mailboxes and teams on the Participants tab, then start the clock.

**Reset between runs:**
- **Full reset** (recommended): reimage from the release image, or restore
  your Clonezilla/Rescuezilla image or pre-flashed SD card. Every run then
  starts from an identical, known state.
- **Soft reset**, for between runs on the same day: the control panel's Reset
  tab. It rewinds the exercise, empties participants' mailboxes and the file
  shares, restores changed websites, undoes whatever was changed on the WordPress
  sites since the exercise started, and puts social media and the news back to their starting posts and stories. With teams, it can
  reset one and leave the others alone.

---

## 5a — Validation checklist

Do this from a **participant device** joined only to the exercise Wi-Fi. That
tests DNS handout and nginx together.

- [ ] In the control panel, choose an exercise, then **Check everything** on the Run tab. It finds nothing that needs fixing.
- [ ] `nslookup ctf.rpl` (or `dig ctf.rpl`) returns the server's address. So
      does `nslookup something-new.rpl` (the wildcard).
- [ ] `http://ripple.rpl/audience` loads and follows the presenter in real time.
- [ ] `http://mail.rpl/`: log in as two mailboxes on **different** domains
      and send between them.
- [ ] A mail client sends on port 587 after logging in, and is refused without
      a login.
- [ ] `http://ctf.rpl/login` accepts the administrator in `credentials.txt`.
- [ ] `http://cyberchef.rpl/` loads.
- [ ] `http://viruspartial.rpl/` loads, and checking a file from the water exercise shows a result.
- [ ] The set-up wizard opens at the address on the server's screen, and changing the login takes the first one off that screen.
- [ ] `http://ripple.rpl/control/` asks for a username and password, and the ones you chose work.
- [ ] After choosing an exercise, each of its websites loads. The control panel's Websites tab lists them.
- [ ] `\\ripple.rpl\injects` opens with the participant login and is
      read-only. `\\ripple.rpl\team` accepts a new file.
- [ ] On the server: `sudo ufw status` lists only the ports in §4.12, and
      `sudo nginx -t` and `sudo named-checkconf` both come back clean.

---

## 6 — Troubleshooting

- **A `.rpl` name doesn't resolve on a participant device.** The device isn't
  using the RIPPLE server for DNS. Check the router's DHCP DNS setting, then
  reconnect the device. Phones with "Private DNS" (Android) or iCloud Private
  Relay may ignore the network's DNS; turn those off.
- **The browser searches instead of opening a site.** Type `http://` in front.
- **CTFd shows "not running yet".** It takes a minute after boot. Check
  `systemctl status ripple-ctfd` and `docker compose -f /opt/ripple/ctfd/compose.yaml ps`.
- **First-boot provisioning failed (images).** Read
  `/var/log/ripple-firstboot.log`, then
  `sudo rm -f /var/lib/ripple/.provisioned && sudo systemctl restart ripple-firstboot`.
- **Windows won't open the share.** Use the participant login, not guest.
  Windows 11 blocks guest SMB by design.
