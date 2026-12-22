<?php
/**
 * One-time setup / maintenance for this platform.
 *
 *   php setup.php            create the database + schema, then seed demo data
 *   php setup.php --reset    DROP the database first, then recreate + seed
 *   php setup.php --no-seed  create schema only, no demo data
 *
 * Run this once per platform after editing config.php with your DB credentials.
 * (If you skip it, the app will also create its schema and seed automatically
 *  on the first request — this script just lets you do it explicitly / reset.)
 */

declare(strict_types=1);

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("setup.php must be run from the command line.\n");
}

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/lib.php';

$reset  = in_array('--reset', $argv, true);
$noSeed = in_array('--no-seed', $argv, true);

try {
    $server = db_server();

    if ($reset) {
        $server->exec('DROP DATABASE IF EXISTS `' . DB_NAME . '`');
        echo "Dropped database " . DB_NAME . "\n";
    }

    $server->exec(
        'CREATE DATABASE IF NOT EXISTS `' . DB_NAME .
        '` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci'
    );
    echo "Database " . DB_NAME . " ready.\n";

    $pdo = db();            // selects the DB and builds the schema
    echo "Schema ready for platform: " . PLATFORM_KEY . "\n";

    if (!$noSeed) {
        $count = (int) $pdo->query("SELECT COUNT(*) c FROM users")->fetch()['c'];
        if ($count > 0) {
            echo "Users already present ($count) — skipping seed. Use --reset to reseed.\n";
        } else {
            require __DIR__ . '/seed.php';
            seed_run($pdo);
        }
    }

    echo "Done.\n";
} catch (Throwable $e) {
    fwrite(STDERR, "Setup failed: " . $e->getMessage() . "\n");
    exit(1);
}
