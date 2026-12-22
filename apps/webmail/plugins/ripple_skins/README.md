# ripple_skins: admin-controlled themes for Roundcube

Lets an administrator decide which skin each mail account sees. You can assign:

- **per account** (e.g. `ceo@contoso.rpl` gets `outlook`)
- **by rule**: wildcards or regex (e.g. `*@fabrikam.rpl` gets `gmail`)
- **by default**, for everyone else

You can also **lock** themes so users can't change their own.

You manage it from **Settings > Mailbox themes** (shown only to admin accounts) or
from the command line, so RIPPLE build and reset scripts can set it up.
Tested on Roundcube 1.6.11 with the Elastic, Outlook Web and Gmail Style skins.

## Install

1. Copy this folder to `roundcube/plugins/ripple_skins`.
2. Enable it in `config/config.inc.php`:

       $config['plugins'] = ['ripple_skins'];

3. Make sure every skin you want to assign is installed in `skins/`. If you use
   `skins_allowed`, list all of them there. Roundcube refuses skins that are not on that list.
4. `cp config.inc.php.dist config.inc.php` and set your admin account(s):

       $config['ripple_skins_admins'] = ['admin@ripple.rpl'];

5. Create the settings file, owned by the user your web server/PHP runs as
   (`www-data` on Debian, Ubuntu and Raspberry Pi OS). From the Roundcube folder:

       sudo install -o www-data -m 640 /dev/null config/ripple_skins.json

   Not sure which user, or still can't save? Open **Settings > Mailbox themes**. If
   saving won't work, the top of the page shows which user PHP runs as and the exact
   command to run. Only the file needs to be writable, not the `config/` folder.

   Docker: run the command inside the container
   (`docker exec -u root <container> install -o www-data -m 640 /dev/null <roundcube>/config/ripple_skins.json`).
   If that folder is a bind mount, set the owner on the host to UID 33 instead
   (`sudo chown 33 config/ripple_skins.json`).

## How a theme is chosen

1. An account assignment (matches the login name or the email address, case-insensitive)
2. Otherwise the first matching rule, top to bottom
3. Otherwise the default theme
4. Otherwise Roundcube's own `$config['skin']`

**Lock on** (default): the assignment always applies and the theme picker disappears
from Preferences. **Lock off**: the assignment applies until a user picks a theme
themselves; once they do, their choice wins.

Changes apply on the user's next page load. Nobody needs to log out.

Rule patterns: `*` and `?` wildcards (`*@fabrikam.rpl`, `finance.*`, `user??@*`), or a
regular expression between slashes (`/^(press|media)\./`).

Accounts appear in the admin table after their first login. To set up accounts that
haven't logged in yet, use "Assign an account that has not logged in yet", a rule, or the CLI.

The **login page** uses the theme last used in that browser, so a participant's
workstation keeps its organisation's look after logout. Browsers that have never logged in
get the default theme. Turn this off with `$config['ripple_skins_login_remember'] = false;`.

## Command line

Run from the Roundcube folder as the web server user:

    sudo -u www-data plugins/ripple_skins/bin/ripple-skins.sh <command>

    list                         default, lock state, accounts and rules
    skins                        installed themes
    show <account>               which theme an account gets, and why
    default <theme|none>
    lock <on|off>
    assign <account> <theme>
    unassign <account>
    rule-add <pattern> <theme>
    rule-del <pattern>
    rules-clear
    import <file.json>           replace everything (validated) from a JSON file
    export                       print the current settings as JSON

Example: per-scenario theme sets for RIPPLE

    ripple-skins.sh import plugins/ripple_skins/examples/scenario-water-utility.json

Keep one JSON file per exercise scenario and `import` the right one when you stage
the platform. The settings live in a single file, so they're included automatically in
disk images (Clonezilla/Rescuezilla) and come back on every reset.

## Storage format

    {
      "default": "outlook",
      "lock": true,
      "users": { "ceo@contoso.rpl": "elastic" },
      "rules": [ { "pattern": "*@fabrikam.rpl", "skin": "gmail" } ]
    }

Writes are atomic (temp file + rename) when the folder is writable, or a locked in-place rewrite when only the file is. The file keeps its owner and mode, so running the CLI with sudo won't lock the web page out. Keep the file outside the web root, or in
Roundcube's `config/` folder, which is denied to the web by default.

## Security notes

- The admin list is set only in the config file, never from the web UI.
- The admin page and its save action are only registered for admin accounts.
  For anyone else the page doesn't exist.
- Only installed (and `skins_allowed`) theme names are accepted, from both the UI and the CLI.

License: GPLv3+ (Roundcube plugin licence).
