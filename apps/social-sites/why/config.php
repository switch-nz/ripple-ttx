<?php
/**
 * Configuration for the why training platform.
 *
 * Edit the database credentials below to match your MariaDB / MySQL server,
 * then run:  php setup.php
 *
 * Environment variables (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS) override
 * these defaults if set, which is handy for containerised deployments.
 */

declare(strict_types=1);

// ---- Platform identity (do not change) ----------------------------------
define('PLATFORM_KEY',     'why');
define('PLATFORM_NAME',    'why');
define('PLATFORM_EDGE',    'follow');      // follow | friend | connect
define('PLATFORM_MAX_LEN', 280);

// Per-platform cookie name so several platforms can share one hostname
// without overwriting each other's login sessions.
define('COOKIE_NAME', 'sid_why');

// ---- Database connection -------------------------------------------------
define('DB_HOST', getenv('DB_HOST') ?: '127.0.0.1');
define('DB_PORT', (int) (getenv('DB_PORT') ?: 3306));
define('DB_NAME', getenv('DB_NAME') ?: 'why_db');
define('DB_USER', getenv('DB_USER') ?: 'root');
define('DB_PASS', getenv('DB_PASS') !== false ? getenv('DB_PASS') : '');
