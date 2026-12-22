<?php
/**
 * Exercise reset / teardown.
 *
 * Returns this platform to a clean state between exercise runs, following the
 * same pattern as the WordPress seed/reset scripts:
 *
 *   ADMINISTRATOR ACCOUNTS ARE NEVER CREATED, MODIFIED OR DELETED.
 *   Administrator user IDs are captured before anything happens and excluded
 *   from every operation; only non-administrator users are removed.
 *
 *   php reset-exercise.php               wipe run content (prompts first)
 *   php reset-exercise.php --yes         skip the confirmation prompt
 *   php reset-exercise.php --yes --seed  wipe, then restore the demo population
 *                                        and re-import the exercise accounts, if
 *                                        data/social-seed.json exists
 *
 * Everything participants published during a run is removed. With --seed the
 * platform comes back up in exactly the pre-incident state: demo accounts,
 * plus the exercise accounts and their seeded posts.
 */

declare(strict_types=1);

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("reset-exercise.php must be run from the command line.\n");
}

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/lib.php';

$args    = $argv ?? [];
$assume  = in_array('--yes', $args, true);
$reseed  = in_array('--seed', $args, true);

try {
    $pdo = db();

    // ---- capture administrators first; they are off limits ----------------
    $admins = $pdo->query("SELECT id, username FROM users WHERE is_admin = 1")->fetchAll();
    $adminIds = array_map(fn($a) => (int) $a['id'], $admins);

    $userCount = (int) $pdo->query("SELECT COUNT(*) c FROM users WHERE is_admin = 0")
        ->fetch()['c'];
    $postCount = (int) $pdo->query("SELECT COUNT(*) c FROM posts")->fetch()['c'];

    echo "Platform: " . PLATFORM_NAME . " (database " . DB_NAME . ")\n";
    echo "  administrators preserved : " . count($adminIds)
        . (count($adminIds) ? " (" . implode(', ', array_map(fn($a) => $a['username'], $admins)) . ")" : "")
        . "\n";
    echo "  non-admin users to remove: $userCount\n";
    echo "  posts to remove          : $postCount\n";

    if (!$assume) {
        echo "\nThis cannot be undone. Type 'reset' to continue: ";
        $line = trim((string) fgets(STDIN));
        if ($line !== 'reset') {
            echo "Aborted.\n";
            exit(0);
        }
    }

    // ---- wipe -------------------------------------------------------------
    // Order avoids relying on cascade behaviour for the tables that have no
    // foreign key (posts.company_id is a plain column).
    $pdo->exec("DELETE FROM likes");
    $pdo->exec("DELETE FROM posts");
    $pdo->exec("DELETE FROM edges");

    // companies / company_followers only exist on the connect platform, but the
    // tables are created everywhere, so this is safe to run unconditionally.
    $pdo->exec("DELETE FROM company_followers");
    $pdo->exec("DELETE FROM companies");

    if ($adminIds) {
        $in = implode(',', array_fill(0, count($adminIds), '?'));
        $pdo->prepare("DELETE FROM sessions WHERE user_id NOT IN ($in)")->execute($adminIds);
        $pdo->prepare("DELETE FROM users WHERE is_admin = 0 AND id NOT IN ($in)")
            ->execute($adminIds);
    } else {
        $pdo->exec("DELETE FROM sessions");
        $pdo->exec("DELETE FROM users WHERE is_admin = 0");
    }

    // restore default settings
    set_setting($pdo, 'registration_open', '1');

    echo "\nWiped. Administrators and their accounts are untouched.\n";

    // ---- optional re-seed --------------------------------------------------
    if ($reseed) {
        echo "\nRestoring demo population...\n";
        require __DIR__ . '/seed.php';
        seed_run($pdo);

        if (!is_file(__DIR__ . '/data/social-seed.json')) {
            echo "No exercise data loaded, so there is nothing else to restore.\n";
            exit(0);
        }
        echo "Re-importing exercise accounts...\n";
        // Runs the importer in-process; it reuses the passwords already issued
        // in data/credentials.csv, so distributed credentials stay valid.
        require __DIR__ . '/import-exercise.php';
    } else {
        echo "Run with --seed to restore the demo population and any exercise accounts,\n";
        echo "or: php setup.php --reset   for a full database rebuild.\n";
    }
} catch (Throwable $e) {
    fwrite(STDERR, "Reset failed: " . $e->getMessage() . "\n");
    exit(1);
}
