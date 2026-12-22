# Facilitator control panel

Runs an exercise: clock, scheduled and manual injects, participant accounts, website defacement and outage, soft reset.
One Python file and one HTML file, no dependencies. Code is in `src/`; `src/README.md` is the full manual.
Includes one exercise pack, `water-ot-dosing`.

**Run safely:** `python3 ripple_panel.py --dry-run`, then http://localhost:8088. Dry-run changes nothing on the system.

**Plugs in:** `platform-build/provision/scripts/80-control-panel.sh`, at ripple.rpl/control/ (127.0.0.1:8090, prefix stripped).
`ripple-panel-setup` writes its first settings.

- **It runs as root, on purpose.** It creates mail accounts, changes websites and resets the platform. Its password is the only protection,
  so the installer generates one, and nobody can claim an unset panel. It's in `/root/ripple/credentials.txt`.
- **Settings, exercise packs and scenario pages** are in `/var/lib/ripple/control-panel`, so an update keeps them.
- **Mail accounts:** it writes `/etc/ripple/participants.list` and runs `ripple-mail-sync`, which joins that with the platform's own list.
- **Files:** each role's files go in `\\ripple.rpl\injects\<role>`. The reset empties `injects` and `team`.
- **Protected:** injects can't take down ctf.rpl, mail.rpl or the panel's own address.
- **Links must be relative** (`api/...`, not `/api/...`), or they break under `/control/`.

**Test:** `tests/check-installed-server.py`, on a test server only. It runs a whole exercise and resets it.

## What's left
1. Decide about shared files: every participant can open every role's folder in `injects`. Separate shares would keep roles apart.
2. Let the reset empty the platform's own mailboxes too, and undo WordPress posts made during a run.
3. Add exercise packs for electricity, ports and airports. Later: the working platform comes first.
4. Let the first-start wizard choose which exercise packs are shown, by sector.
