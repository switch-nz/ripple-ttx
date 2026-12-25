# CTF: RIPPLE look for CTFd

The player theme (`theme/ripple/`) and admin skin (`plugin/ripple/`) for CTFd 3.8.9. CTFd's own files aren't changed.
`README.md` covers colours, behaviour and rebuilding. `ripple-ctfd-preview.png` shows the result.
The colours and logo here come from the control panel, so use this as the brand reference for other apps.

**Plugs in:** `platform-build/provision/scripts/60-ctfd.sh`, at ctf.rpl. That script is the version shipped with the theme.

**Reset:** the control panel's reset runs `ripple-ctf-reset` (in `platform-build/provision/config/bin`). Solves, attempts, awards and opened hints
go, and challenges get their full points back. Challenges, accounts, teams, notifications and settings stay.

## What's left
1. Install on 26.04 and check the setup wizard, challenge window, scoreboard and an admin page.
2. Confirm in the browser's network tab that nothing is requested from the internet.
3. Add challenge content. None is included here.
