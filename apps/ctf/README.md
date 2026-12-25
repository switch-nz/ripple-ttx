# RIPPLE look for CTFd

Two pieces, both installed by `provision/scripts/60-ctfd.sh` and bind-mounted
read-only into the CTFd container. No CTFd core files are edited.

| Piece | Path in container | What it does |
|---|---|---|
| `theme/ripple` | `/opt/CTFd/CTFd/themes/ripple` | Player-facing theme: home, log in/register, challenges, challenge window, scoreboard, profiles, teams, notifications, settings, setup wizard, error pages. Light and dark mode. |
| `plugin/ripple` | `/opt/CTFd/CTFd/plugins/ripple` | Admin panel skin (sidebar shell, top bar with event clock, restyled Bootstrap 4) and pre-selects the RIPPLE theme for the setup wizard. |

Built for CTFd **3.8.9** (the version RIPPLE pins). Everything is bundled:
fonts (Manrope, JetBrains Mono, Font Awesome), icons and charts. Nothing loads
from the internet.

## Brand

Taken from the RIPPLE mark used in the facilitator control panel: three nested
rounded squares with a face.

| Token | Hex | Use |
|---|---|---|
| Tide | `#3b6fe3` | Primary actions, solved challenges, first place, inner ring |
| Shallows | `#8cc1f6` | Middle ring, second place, hover edges |
| Foam | `#d9e9fc` | Outer ring, third place, tracks |
| Ink | `#172338` | Headings |
| Paper | `#eef4fb` | Page background |

All colours live in `theme/ripple/assets/scss/includes/ripple/_tokens.scss`
(player side) and `plugin/src/_tokens.scss` (admin), so a palette change is a
one-file edit in each.

The wordmark follows the control panel: the last two letters of a one-word
event name take the accent (RIPP**LE**). Multi-word names stay plain.

## Behaviour worth knowing

* **Setup wizard**: the plugin points CTFd at the `ripple` theme until setup is
  finished, so the wizard is branded. The wizard's theme drop-down defaults to
  `ripple` and social sharing defaults to off (the platform is offline). The
  "theme colour" picker is removed because it repaints the navbar over the theme.
* **Home page**: CTFd writes an advert for ctfd.io into the index page during
  setup. While the index page still holds that stock text (or is empty), the
  theme shows a RIPPLE welcome page with the event name and description. Edit
  the index page in *Admin > Pages* and your content is shown instead. Admins
  see a small note on the welcome page saying so.
* **Uploaded logo**: if a logo is set in *Admin > Config > Logo*, it replaces
  the mark and name in the navbar.
* **Event clock**: when start/end times are set (*Admin > Config > Start and
  End Time*), the navbar and admin top bar count down to the start, then to the
  end. It turns amber in the last 15 minutes.
* **Charts** use the RIPPLE palette and redraw when a player flips light/dark.

## Resetting

The control panel's reset runs `ripple-ctf-reset` (in `platform-build/provision/config/bin`). Solves, attempts, awards and opened hints
go, and challenges get their full points back. Challenges, accounts, teams, notifications and settings stay.

## Changing the theme

Player theme (Vite + Bootstrap 5.3, same toolchain as CTFd's core theme):

```bash
cd theme/ripple
yarn install          # needs internet, once
yarn build            # writes static/ (commit it; the platform never builds)
```

Admin skin (Sass + Bootstrap 4.3, matching CTFd's admin panel):

```bash
cd plugin/src
npm install           # needs internet, once
npm run build         # writes ../ripple/assets/css/
```

Re-run `60-ctfd.sh` (or copy the folders to `/opt/ripple/ctfd/` and
`systemctl restart ripple-ctfd`) to deploy.

## Upgrading CTFd

The theme is a fork of CTFd's `core` theme for 3.8.x and keeps every Alpine
component and template block CTFd's JavaScript and challenge-type plugins rely
on. The admin skin replaces only `admin/base.html` (via `override_template`)
and keeps all of its blocks. After a CTFd upgrade, check the challenge window,
the setup wizard and an admin page; those are where upstream changes would show.

The theme is derived from CTFd's core theme and keeps its Apache 2.0 licence
(`theme/ripple/LICENSE`).
Manrope and JetBrains Mono are under the SIL Open Font License (`OFL.txt` beside each copy). Font Awesome Free's licence is at the top of the built stylesheet.
