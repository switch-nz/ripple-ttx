<?php
/**
 * Configuration for "things" — a self-hosted news website for training use.
 *
 * Edit the database credentials below to match your MariaDB / MySQL server,
 * then run:  php setup.php
 *
 * Environment variables (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS) override
 * these defaults if set.
 */

declare(strict_types=1);

define('SITE_NAME',    'things');
define('SITE_TAGLINE', 'New Zealand news, and a bit of everything else');
define('COOKIE_NAME',  'sid_things');

// Sections shown in the navigation and offered in the article editor.
define('CATEGORIES', [
    'National', 'World', 'Politics', 'Business',
    'Sport', 'Entertainment', 'Technology', 'Life & Style',
]);

// ---- Database connection -------------------------------------------------
define('DB_HOST', getenv('DB_HOST') ?: '127.0.0.1');
define('DB_PORT', (int) (getenv('DB_PORT') ?: 3306));
define('DB_NAME', getenv('DB_NAME') ?: 'things_db');
define('DB_USER', getenv('DB_USER') ?: 'root');
define('DB_PASS', getenv('DB_PASS') !== false ? getenv('DB_PASS') : '');
