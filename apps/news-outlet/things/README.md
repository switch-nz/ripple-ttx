# things — a self-hosted news website for training

**things** is a Stuff-style New Zealand news site you can run entirely offline for
training and simulation. Visitors read articles and take the *Things Quiz* with no
login; a private admin console lets editors publish articles (with images) and build
quizzes. Same self-contained architecture as the social platforms: one PHP app, one
MySQL/MariaDB database, no frameworks, no internet.

> Everything here is fictional demo content for training. It is not a real news
> service and isn't affiliated with Stuff or any publisher.

---

## Requirements

- **PHP 7.4+** (8.x recommended) with `pdo_mysql`, `mbstring`, and `fileinfo`
  (all standard on a typical install).
- **MariaDB 10.2+ / MySQL 5.7+**.
- A web server, or just PHP's built-in server.

```bash
php -v
php -m | grep -E 'pdo_mysql|mbstring|fileinfo'
```

---

## Setup

1. Edit `config.php` and set your database credentials (`DB_HOST`, `DB_NAME`,
   `DB_USER`, `DB_PASS`).
2. Create the database, schema, and demo content:
   ```bash
   php setup.php
   ```
   - `php setup.php --reset` drops and rebuilds everything (fresh cohort).
   - `php setup.php --no-seed` builds empty tables only.

   (If you skip this, the site also creates its schema and seeds on first request.)

The `uploads/` folder must be writable by the web/PHP user (e.g. `www-data`) so
images and generated hero graphics can be saved:
```bash
chown -R www-data:www-data uploads && chmod 775 uploads
```

---

## Running

Serve this folder as its own web root.

**PHP built-in server (simplest):**
```bash
php -S 0.0.0.0:8090 router.php
```
Then open `http://<server-ip>:8090/`.

**Apache (mod_php):** point a VirtualHost `DocumentRoot` here with
`AllowOverride All`; the bundled `.htaccess` routes `/api/*` to `api.php`.

**nginx + PHP-FPM:**
```nginx
server {
    listen 8090;
    root /var/www/things;
    index index.html;

    location ^~ /api {
        include fastcgi_params;
        fastcgi_pass unix:/run/php/php-fpm.sock;   # your FPM socket
        fastcgi_param SCRIPT_FILENAME $document_root/api.php;
    }
    location / { try_files $uri $uri/ =404; }
    location ~ \.php$ { return 404; }   # don't run uploads or config.php directly
}
```
(Don't include `snippets/fastcgi-php.conf` in the `/api` block — its `try_files`
would 404 the virtual routes.)

---

## Using it

**Readers** just browse — homepage with a lead story, sections
(National, World, Politics, Business, Sport, Entertainment, Technology, Life & Style),
article pages, search, and the *Things Quiz* with instant right/wrong feedback and a
final score.

**Admins** click **Admin** in the footer and sign in:

- **Username:** `admin`  **Password:** `admin123`

From the console you can:
- Create / edit / delete articles — headline, section, byline, standfirst, body
  (blank line between paragraphs), a **hero image upload**, and a published/draft toggle.
  Drafts are hidden from the public site but visible to signed-in admins.
- Create / edit / delete quizzes — a title plus any number of questions, each with
  four options, a correct answer, and an optional explanation.

Change the admin password after first login by reseeding, or add your own admin row
to the `admins` table (passwords use PHP `password_hash`).

---

## Seeded content

- **16 articles** spread across every section, each with a generated hero image.
- **2 Things Quizzes** (general knowledge, and world & science), 10 questions each.

Reset to this clean state anytime with `php setup.php --reset`.

---

## Image uploads

The admin image picker accepts JPEG, PNG, GIF and WebP up to 6 MB, verified by file
contents (not filename) and stored with random names in `uploads/`. That folder ships
with an `.htaccess` disabling script execution, and the nginx sample blocks `.php`
there too. If you want larger images, raise `upload_max_filesize` / `post_max_size`
in `php.ini`.

---

## File layout

```
config.php   site + database configuration (the file you edit)
lib.php      PDO connection, schema, admin auth, serialization, uploads
api.php      REST API — public read routes + /api/admin/* editor routes
seed.php     demo articles (with hero images) + Things Quizzes + admin account
setup.php    CLI: create DB, build schema, seed  (--reset / --no-seed)
router.php   dispatcher for `php -S`
.htaccess    Apache rewrite: /api/* -> api.php
index.html   the site shell + styling
app.js       the whole front end (public site, quiz, admin console)
uploads/     images + generated hero art — writable, served statically
```
