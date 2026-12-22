<?php
/**
 * One-time setup / maintenance for "things".
 *
 *   php setup.php            create the database + schema, then seed demo content
 *   php setup.php --reset    DROP the database first, then recreate + seed
 *   php setup.php --no-seed  create schema only, no demo content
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

    $pdo = db();
    echo "Schema ready.\n";

    if (!$noSeed) {
        $count = (int) $pdo->query("SELECT COUNT(*) c FROM admins")->fetch()['c'];
        if ($count > 0) {
            echo "Content already present — skipping seed. Use --reset to reseed.\n";
        } else {
            require __DIR__ . '/seed.php';
            seed_run($pdo);
        }
    }
    echo "Done. Admin login: admin, " . (getenv('ADMIN_PASSWORD') ? "password from ADMIN_PASSWORD" : "password admin123") . "\n";
} catch (Throwable $e) {
    fwrite(STDERR, "Setup failed: " . $e->getMessage() . "\n");
    exit(1);
}
