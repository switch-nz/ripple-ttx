# Rules for every RIPPLE thread

Read `00-START-HERE.md` for the map, then the BRIEF.md of the app you're working on.

## Priority
Get the whole platform installed and working first, following the plan in `00-START-HERE.md`. Don't start on new exercises or the OT
simulator until the project owner says so.

## Who this is for
- The general public. Everything here must be generic, fictional and safe to publish. No client, employer or private exercise material.
- It is modular. Each app must install, run and be left out on its own, without breaking the others.

## Fixed decisions
- Everything works fully offline: no CDNs, remote fonts, external APIs, telemetry or update checks at runtime.
- Exercise names use `.rpl`, not `.local`.
- Target is Ubuntu Server 26.04 LTS on x86-64, ARM64 and Raspberry Pi: PHP 8.5, Dovecot 2.4, Roundcube 1.7, CTFd 3.8.9.
- Prefer the standard library and dependency-light code. Don't add a framework where a short script will do.
- Full reset is a disk image (Clonezilla/Rescuezilla). The control panel's soft reset is for between exercises.
- Releases ship a ready-to-run image with a first-start wizard (sector and basic settings), so keep settings in config files, not code.
- The people running it are not technical. Anything they touch needs plain English and no terminal.

## Where things go
- Edit app code in `apps/` only. `platform-build/provision/files/` holds copies that `load-apps.sh` replaces.
- Don't work outside your thread's folder. If another part must change, say what and why.
- Every component has a `RIPPLE_ENABLE_` switch and must install without the others. Record passwords with `credential` from `common.sh`,
  and never ship a fixed one. The one exception, by the project owner's choice, is the control panel's starting login (ripple / ripple),
  which the panel keeps asking to have changed.
- When an app changes how it plugs in, update its BRIEF.md in the same piece of work.
- Run the checks in `tests/` before finishing, and add to them when you add a feature.
- Test before saying something works, and list what you couldn't test.

## How apps plug into the platform
| App | Listens on | Data | Run by |
|---|---|---|---|
| Presentation | 127.0.0.1:8080 | `/var/lib/ripple/slidesynq` | `ripple-slidesynq` service, user `ripple-app` |
| Control panel | 127.0.0.1:8090, `/control` prefix stripped | `/var/lib/ripple/control-panel` | `ripple-control-panel` service, runs as root by design |
| Social sites, news | nginx + php-fpm | MariaDB `<app>_db`, `/var/www/<app>/uploads` | `www-data` |
| VirusPartial | nginx only | `/var/www/html/viruspartial.rpl/results` | static files |
| CTFd | 127.0.0.1:8000 (Docker) | `/var/lib/ripple/ctfd` | `ripple-ctfd` service |
| Webmail | nginx + php-fpm | SQLite in `/var/lib/roundcube` | `www-data` |
| WordPress | nginx + php-fpm | `/var/www/html/<site>`, one database each | `www-data` |

Mail accounts come from two lists that `ripple-mail-sync` joins: `/etc/ripple/mail-users.list` (the platform) and
`/etc/ripple/participants.list` (the control panel). Never write Postfix or Dovecot files directly.

## Secrets
- This repository is public. Anything pushed stays public, even after it is deleted.
- No real passwords, keys or hashes in code, docs or Git.
- Exercise logins and answer keys are facilitator material. They must never be reachable from a participant's browser.
