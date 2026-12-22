# Social & news simulation sites — slots

Put each app's code in its own folder here. The folder must contain the app's
`api.php` front controller. Any app whose folder is missing is skipped.

| Folder | Site | What it is |
|---|---|---|
| `why/` | `http://why.rpl` | X/Twitter-style: one-way follow, 280 characters |
| `fakebook/` | `http://fakebook.rpl` | Facebook-style: mutual friends |
| `linkup/` | `http://linkup.rpl` | LinkedIn-style: connections and company pages |
| `things/` | `http://things.rpl` | News site with articles and a public quiz |

`provision/scripts/55-social.sh` sets up each app it finds:

- creates `<app>_db` and a shared `social_apps` database user, with a random
  password recorded in `/etc/ripple/social.env`;
- copies the code to `/var/www/<app>`;
- runs `setup.php` as `www-data`;
- adds the nginx site.

The database login reaches the apps as `DB_USER` / `DB_PASS` (FastCGI
parameters, which PHP's `getenv()` reads), so `config.php` needs no edits.
Nginx only ever runs `api.php`, whatever `.php` file is requested.

The administrator and demo account passwords are generated on each server and
recorded in `/root/ripple/credentials.txt`.
