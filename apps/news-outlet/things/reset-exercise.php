<?php
/**
 * Puts the news site back to its default stories and quizzes. Every other story goes, including ones written in the
 * editor. Administrators and their passwords stay.
 *
 *   php reset-exercise.php --yes
 */

declare(strict_types=1);

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("reset-exercise.php must be run from the command line.\n");
}
if (!in_array('--yes', $argv, true)) {
    exit("This deletes every story and quiz, then puts the default ones back. Run it with --yes to go ahead.\n");
}
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/lib.php';
require_once __DIR__ . '/seed.php';

try {
    $pdo = db();
    $pdo->beginTransaction();  // so readers never see an empty site, and a fault changes nothing
    $pdo->exec('DELETE FROM quiz_questions');
    $pdo->exec('DELETE FROM quizzes');
    $pdo->exec('DELETE FROM articles');
    seed_run($pdo);
    $pdo->commit();
} catch (Throwable $e) {
    fwrite(STDERR, 'Reset failed: ' . $e->getMessage() . "\n");
    exit(1);
}
foreach (glob(upload_dir() . '/*') ?: [] as $file) {  // pictures from deleted stories
    if (is_file($file) && !str_starts_with(basename($file), 'seed-') && basename($file)[0] !== '.') {
        @unlink($file);
    }
}
