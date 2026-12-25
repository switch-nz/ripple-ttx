# Checks

GitHub runs these on every pull request and before every release. You can run them on any Linux computer.

| Command | Checks | Needs |
|---|---|---|
| `bash tests/check-platform.sh` | Scripts, settings, app code, the app loader, and that nothing private would be published | shellcheck, PHP, python3-yaml |
| `python3 tests/check-websites.py` | The organisations' websites: links, pictures, and that every number and address is invented. `check-platform.sh` runs it too | Python |
| `bash tests/check-network-change.sh` | Changing the server's address, and putting it back, with a pretend network. `check-platform.sh` runs it too | jq |
| `bash tests/check-social-sites.sh` | why, fakebook, linkup and things in a real database: starting posts and stories, posting during an exercise, the reset | PHP with pdo_mysql, a throwaway MariaDB |
| `python3 apps/presentation/tests/end_to_end.py` | A presenter and a participant in two browsers | Playwright, Chrome, Node.js |
| `python3 apps/viruspartial/tests/end_to_end.py` | Checking files and hashes | Playwright, Chrome |
| `python3 apps/control-panel/tests/exercise_packs.py` | Every exercise from start to finish, in rehearsal. `check-platform.sh` runs it too | Python |
| `python3 apps/control-panel/tests/teams.py` | Two teams side by side in every exercise, in rehearsal: neither sees the other's messages, files or websites. Also that only the chosen exercise's websites and accounts exist, and that nothing a group did is lost without asking. `check-platform.sh` runs it too | Python |
| `python3 apps/control-panel/tests/setup_wizard.py` | The first-start wizard, on a computer and a phone. Changes nothing | Playwright, Chrome |
| `python3 apps/control-panel/tests/slides.py` | The control panel changing the presentation's slides | Node.js |
| `python3 apps/control-panel/tests/logo.py` | Adding a logo, and where it appears | Playwright, Chrome, Node.js |
| `python3 apps/control-panel/tests/team_sheets.py` | Making teams, printing their sheets, opening one with a team's code, and that no team sees another's | Playwright, Chrome |
| `python3 apps/control-panel/tests/report.py` | Notes, results, participants' feedback and the printed report, and that nobody else can read them | Playwright, Chrome |
| `python3 apps/control-panel/tests/quick_notes.py` | One-tap notes about each team, and the record of its first reply, post and website change | Playwright, Chrome |
| `python3 apps/control-panel/tests/team_log.py` | Two teams and one group keeping their logs, that no team sees another's, and what the facilitator puts in the report | Playwright, Chrome |
| `python3 apps/control-panel/tests/ready_check.py` | The "Ready to start?" check: that it notices each thing broken on purpose, names the right fix, and leaves nothing behind | Playwright, Chrome |
| `python3 apps/control-panel/tests/care.py` | Backups, restoring and updating on the Settings tab, with a stand-in doing the work | Playwright, Chrome |
| `python3 apps/control-panel/tests/mailboxes.py` | Choosing a mailbox for each role or for each person | Playwright, Chrome |
| `python3 apps/control-panel/tests/settings.py` | The Settings tab, the facilitator's login and the reminders, on a computer and a phone. Changes nothing | Playwright, Chrome |
| `python3 apps/control-panel/tests/people.py` | Co-facilitators' and observers' logins: what each can see and do, what the server refuses, and whose name goes on a note | Playwright, Chrome |
| `python3 apps/control-panel/tests/builder.py` | Making, editing, sharing and running an exercise in the builder, and refusing harmful files | Playwright, Chrome |
| `sudo python3 tests/check-installed-server.py --wipe` | A whole exercise on an installed server, the reset, two teams side by side, then the first-start wizard | A new **test** RIPPLE server. It wipes participants and changes the password |
| `python3 tests/check-update-signing.py` | That an update which is unsigned, signed by someone else, changed or incomplete is refused, and that a download which doesn't match its checksum is never used. `check-platform.sh` runs it too | Bash, OpenSSL |
| `sudo python3 tests/check-backup-and-update.py --wipe` | Backing up a server, spoiling it and restoring it, then updating it: once properly, with updates that aren't genuine, once with an update that fails and once with the power cut half way | A new **test** RIPPLE server |
| `sudo bash tests/check-partial-install.sh --wipe` | Installing only some components, then adding others | A clean **test** Ubuntu 26.04 machine |
| `sudo bash tests/check-image.sh <image.iso>` | Installing a PC image on a virtual machine with no internet, and its first start. With an update file as well, updating it from a USB stick and from the file. Release runs it | QEMU and `/dev/kvm` |

The first nineteen don't build or start a RIPPLE server. To check an image by hand, use the validation checklist in `platform-build/docs/BUILD-GUIDE.md`.
