# Social media sites

Three separate PHP and MariaDB apps: `why/` (like X), `fakebook/` (like Facebook) and `linkup/` (like LinkedIn, built around company pages).

## In RIPPLE

The sites ship with invented accounts only: demo people from `seed.php`, and the exercises' region from `data/world.json`.
Several files, such as `common.js`, are the same in all three, so a fix usually needs making three times.

**Plugs in:** `platform-build/provision/scripts/55-social.sh`, at why.rpl, fakebook.rpl and linkup.rpl.
Every team shares these sites. `ripple-teams` gives the exercise's organisation an account on each site for each team, such as `aquaflow_water_blue`, using the app's own code through `config/lib/social-account.php`, so check that file when accounts or company pages change.

**What's there before an exercise:** `data/world.json` has the region's residents, media and community pages with their posts, and the
organisations with theirs. `world.php` adds the people when a site is set up or reset. An organisation gets its account only while an exercise uses it:
`ripple-teams` does that, and gives teams that play the same organisation different posts. Its key is its website's name with underscores.

**During an exercise:** the control panel sends posts through `ripple-social`, which runs each site's `publish.php`. An account is made for a name
that's new. When the clock starts, the starting posts are moved forward in time so they look recent.

**Reset:** `ripple-social-reset` runs `reset-exercise.php --yes --seed` on each site, then `ripple-teams accounts`. `tests/check-social-sites.sh`
checks that everything comes back exactly as it was.

To load your own organisations and posts, see [EXERCISE-README.md](EXERCISE-README.md).

The rest of this page is for running the sites by themselves, without RIPPLE.

---

Three **independent, self-hosted** social networks for offline training / simulation.
Each platform is its own standalone PHP application with its own database, so you can
run all three on one box or split them across separate servers.

| Folder      | Platform | Mimics    | Relationship | Post limit |
|-------------|----------|-----------|--------------|------------|
| `why/`      | why      | Twitter/X | follow (one-way) | 280 |
| `fakebook/` | Fakebook | Facebook  | friend (mutual)  | 5000 |
| `linkup/`   | LinkUp   | LinkedIn  | connect (mutual) | 3000 |

Each folder is completely self-contained — copy just `why/` to a server and it runs
on its own. There is no shared code or shared database between platforms, so accounts,
feeds and social graphs are fully isolated (a why user does not exist on LinkUp).

### LinkUp is company-page focused

LinkUp centres on **company pages** rather than a personal feed. Signed-in users can
create pages, and a page's owner posts updates *as the company*; everyone else can
follow pages and see their updates. The home screen leads with company updates and a
"post as a page you manage" composer (or a prompt to create one), with personal posts
tucked into a secondary "From your network" tab. The seed includes several company
pages — each with a logo, updates and followers — owned by the demo users, so logging
in as (for example) `jordan-price` shows the "post as a page" flow immediately, while
the `admin` account starts with none and sees the "create a page" prompt.

These company features are active only on LinkUp (the `connect` platform); why and
Fakebook are unaffected.

---

## Requirements

- **PHP 7.4+** (8.1+ recommended) with the `pdo_mysql` and `mbstring` extensions
  (both are enabled by default in almost every PHP install).
- **MariaDB 10.2+ or MySQL 5.7+**.
- A web server, or just PHP's built-in server. No Composer, no framework, no internet.

Check your PHP quickly:

```bash
php -v
php -m | grep -E 'pdo_mysql|mbstring'
```

---

## Setup (per platform)

Do this once for each of the three folders. The steps are identical; only the folder
and database name change.

### 1. Configure the database connection

Edit `why/config.php` (and the same in `fakebook/`, `linkup/`) and set your DB
credentials:

```php
define('DB_HOST', getenv('DB_HOST') ?: '127.0.0.1');
define('DB_PORT', (int) (getenv('DB_PORT') ?: 3306));
define('DB_NAME', getenv('DB_NAME') ?: 'why_db');   // one DB per platform
define('DB_USER', getenv('DB_USER') ?: 'root');
define('DB_PASS', getenv('DB_PASS') !== false ? getenv('DB_PASS') : '');
```

The DB user needs permission to `CREATE DATABASE` (for first-time setup) or you can
pre-create the three databases yourself and grant the user access to them.

### 2. Create the schema and load demo data

```bash
cd why      && php setup.php
cd ../fakebook && php setup.php
cd ../linkup   && php setup.php
```

`setup.php` creates the database, builds the tables, and seeds demo accounts + posts.

Options:
- `php setup.php --reset`   — **drops** the database and rebuilds it from scratch (fresh cohort).
- `php setup.php --no-seed` — create empty tables, no demo data.

> If you skip `setup.php`, each app also creates its schema and seeds demo data
> automatically on the first web request — but running it explicitly is recommended
> so you control when the reset happens.

---

## Running

Each platform must be served with **its own folder as the web root** so that the
`/api` and `/common.js` paths resolve correctly.

### Option A — PHP built-in server (simplest, great for a training lab)

One command per platform, each on its own port:

```bash
cd why      && php -S 0.0.0.0:8081 router.php
cd fakebook && php -S 0.0.0.0:8082 router.php
cd linkup   && php -S 0.0.0.0:8083 router.php
```

Then open `http://<server-ip>:8081/` (why), `:8082/` (Fakebook), `:8083/` (LinkUp).

### Option B — Apache (mod_php)

Point a VirtualHost DocumentRoot at each folder. A ready-made `.htaccess` (already
included in each folder) routes `/api/*` to the PHP front controller, so you just need
`AllowOverride All` and `mod_rewrite` enabled:

```apache
<VirtualHost *:80>
    ServerName why.training.rpl
    DocumentRoot /var/www/social/why
    <Directory /var/www/social/why>
        AllowOverride All
        Require all granted
    </Directory>
</VirtualHost>
```

Repeat for `fakebook` and `linkup` (different ServerName or port).

### Option C — nginx + PHP-FPM

```nginx
server {
    listen 8081;
    root /var/www/social/why;
    index index.html;

    location /api/ { try_files $uri /api.php$is_args$args; }
    location = /api { rewrite ^ /api.php last; }

    location ~ \.php$ {
        fastcgi_pass unix:/run/php/php-fpm.sock;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root/api.php;
    }

    location ~* \.(?:config)\.php$ { deny all; }  # never serve config.php
}
```

Duplicate the server block for the other two platforms on ports 8082 / 8083.

### Option D — nginx in front, Apache serving the PHP (all three in one folder)

If Apache already runs the PHP (mod_php) and you just want nginx as the public
front end, put the three folders inside one Apache docroot and reverse-proxy to it.
The frontends use **relative** paths, so serving them from subfolders works.

Apache (e.g. listening only on localhost:8080):

```apache
# /etc/apache2/ports.conf ->  Listen 127.0.0.1:8080
<VirtualHost 127.0.0.1:8080>
    DocumentRoot /var/www/social          # contains why/ fakebook/ linkup/
    <Directory /var/www/social>
        AllowOverride All                  # lets each folder's .htaccess route /api
        Require all granted
    </Directory>
</VirtualHost>
```

nginx (public):

```nginx
server {
    listen 80;
    server_name training.example.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Access the platforms at `http://training.example.com/why/`,
`.../fakebook/`, and `.../linkup/`. Each folder's bundled `.htaccess` rewrites
`/<folder>/api/*` to that platform's PHP, and the app strips the folder prefix
automatically. (Keep the trailing slash — `/why/` not `/why` — so the relative
paths resolve; Apache's `DirectoryIndex` will redirect to add it.)

To give each platform its own hostname instead, run three Apache vhosts (one
DocumentRoot per folder) and one nginx `server { }` block per hostname, each
`proxy_pass`-ing to the matching Apache port.

---

## Accounts

Seeded on every platform:

- **Admin:** `admin` / `admin123` — can open/close public registration from the in-app
  admin panel.
- **Demo users:** all use the password `password`, or `DEMO_PASSWORD` if it's set. The RIPPLE installer generates both passwords.
  - why: `maya_dev`, `newsroom_now`, `astro_kate`, `cheftom`, `gamer_lee`
  - Fakebook: `sarah.jones`, `mike.reynolds`, `community.hub`, `grandma.rose`, `dave.plumbing`
  - LinkUp: `jordan-price`, `priya-nair`, `marcus-hire`, `elena-founder`, `sam-designs`

### "No need for trainees to register, but accounts exist initially"

Registration is **open by default** so you can create accounts. Once your accounts
exist, log in as `admin` on each platform and toggle **registration off** in the admin
panel — trainees then simply log in with the accounts you've provided. The setting is
per platform, stored in the `settings` table, so you can lock one platform while leaving
another open.

---

## How it fits together (per folder)

```
config.php    platform identity + DB credentials (the only file you edit)
lib.php       PDO connection, schema, auth, JSON helpers, serialization
api.php       REST API front controller — all /api/* endpoints
seed.php      this platform's demo users / posts / graph (admin + 5 users)
setup.php     CLI: create DB, build schema, seed  (--reset / --no-seed)
router.php    dispatcher for `php -S`
.htaccess     Apache rewrite: /api/* -> api.php
index.html    the platform's single-page frontend
common.js     shared, dependency-free API client (identical on all three)
uploads/      user-uploaded images — writable, served statically, non-executable
```

The database schema (per platform DB): `users`, `posts`, `likes`, `edges`
(social graph), `sessions`, and a `settings` key/value table.

---

## Image uploads

Users can attach an image to any post **or comment** using the "📷 Photo" button
in the composer. Uploaded files are stored per-platform in that platform's
`uploads/` folder and referenced by posts in the database.

**Profile photos:** on their own profile, users click their avatar (📷 badge) to
upload a picture. It replaces the coloured initials everywhere they appear —
posts, comments, profile, and suggestions. Seeded demo accounts start with
initials until a photo is set. Avatars go through the same `/api/upload` path and
storage as post images.

- **Allowed types:** JPEG, PNG, GIF, WebP. The type is verified from the file's
  actual contents (not the filename), and files are saved with a random name.
- **Size limit:** 5 MB in the app. Your PHP config must also allow it — check
  `upload_max_filesize` and `post_max_size` in `php.ini` (raise both to e.g. `6M`
  if needed) and reload PHP-FPM/Apache.
- **Permissions:** the `uploads/` folder must be writable by the web/PHP user
  (often `www-data`). After deploying:
  ```bash
  chown -R www-data:www-data /var/www/why/uploads   # per platform
  chmod 775 /var/www/why/uploads
  ```
  (The app will also try to create the folder on first upload.)

### Keep uploads non-executable

Uploaded files are served as static images, so make sure the web server never
runs them as code:

- **Apache:** each `uploads/` folder ships with an `.htaccess` that turns off the
  PHP engine and denies script types — no action needed (requires
  `AllowOverride All`, which you already have).
- **nginx:** the `location ~ \.php$ { return 404; }` line in the sample config
  already prevents any `.php` under the docroot (including `uploads/`) from
  executing. If you didn't use that block, add a guard:
  ```nginx
  location ^~ /uploads/ {
      location ~ \.php$ { return 404; }   # never execute uploaded files
  }
  ```

---

## Notes for a training environment

- **Passwords** are stored with PHP's `password_hash()` (bcrypt). Even so, this is a
  training sandbox — don't expose it to the public internet and don't use real
  credentials.
- **Sessions** use a per-platform cookie (`sid_why`, `sid_fakebook`, `sid_linkup`),
  so hosting several platforms on the *same* hostname/IP won't log people out of one
  when they visit another.
- **Reset between cohorts:** `php setup.php --reset` in each folder gives every group an
  identical, clean starting state.
- **Fully offline:** nothing here calls out to the internet; no CDNs, no external fonts,
  no analytics.

Want any of these added? Media/image uploads, direct messages, notifications, or a
bulk CSV account importer for large classes — each can be layered on without changing
the architecture.
