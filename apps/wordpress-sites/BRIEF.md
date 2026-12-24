# WordPress exercise sites

Ordinary-looking websites for the fictional organisations in the exercises. They can be defaced, taken offline, or turned on and off.

| Site | Who | Used by |
|---|---|---|
| aquaflow-water, northgrid-energy, merrowbank-hospital, tidewell-homewares, portwick-council | The organisation in each sector | Every exercise in that sector |
| portmaris, skyharbour-airport | A port and an airport | Nothing yet |
| kestrel-automation | The water plants' control systems | Murky Waters |
| fernbrook-systems, candlewick-metering, larkpost-health, parcelwren, counterleaf-forms | One supplier for each sector | Third-party breach |
| locksmiths | A criminal group's leak site | Ransomware. Off until the criminals' message is sent |

**Plugs in:** `platform-build/provision/scripts/20-wordpress.sh` copies this folder to `/opt/ripple/wordpress`. When an exercise is chosen, `ripple-teams`
runs `ripple-wp-site` for each site it uses, and deletes the last exercise's. That takes about 3 seconds a site, and no internet. Without the control panel,
the installer makes every site in `provision/config/sites.list`. `ripple-wp-site` makes the WordPress site in `/var/www/html/<site>`, then `ripple-wp-content` gives it the theme and its
folder from `content/`. The folder is the first part of the address, unless `sites.list` names another.

- `theme/` is one theme for every site. Fonts are in it (SIL Open Font License), and nothing is loaded from the internet.
- `content/<site>/` is what makes a site itself: `site.json` (names, menus, news, timetables), `home.html`, `pages/`, `site.css` and `art/`.
- `seed.php` turns that into ordinary WordPress pages and posts, once. A site that already has pages of its own is left alone.
- News that comes with a site is always "3 days ago", and timetables follow the server's clock, so nothing goes out of date.
- **During an exercise,** sign in at `http://<site>.rpl/wp-admin/` with the WordPress login under Settings in the control panel. A post in the
  *Alerts* category appears across the top of every page for three days.
- **The reset undoes what was written during the exercise.** `ripple-wp-rewind` copies every WordPress site's pages, news, comments, pictures,
  settings and accounts when the clock starts, and the reset puts the copy back. What was there before the start stays.
- **Participants run their own organisation's site.** `ripple-teams` gives them an administrator login, `team` or one for each team such as `team-blue`. `ripple-guard.php`,
  a must-use plugin on every site, stops that login adding or editing code, moving the site's address or touching the facilitator's account.
- **With teams,** each has its own copy at an address such as `blue.aquaflow-water.rpl`, and there is no original.
- Links are relative to the site, so the same content works at another address, such as one for each team.
- `.ripple-site.json` in the site's folder tells the control panel what the site is and which addresses are on its pages. It isn't served.
  Mail to those addresses reaches the facilitator.
- There are no sign-in or payment forms, so nobody types a real password or card number into one.

**To add a site,** copy a folder in `content/`, change it, and add a line to `sites.list`. Keep phone numbers in 0800 555 0100 to 0199.

**Test:** `python3 tests/check-websites.py`.
