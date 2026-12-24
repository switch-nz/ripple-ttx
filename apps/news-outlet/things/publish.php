<?php
/**
 * Puts an exercise's stories on the news site. Run by the control panel, through ripple-social:
 *
 *   php publish.php            with JSON on standard input: {"news": [{"title": "...", "category": "National", "summary": "...", "body": "..."}]}
 *   php publish.php refresh    makes the default stories look recent, when an exercise starts
 *
 * Paragraphs in "body" have an empty line between them. "byline" is optional.
 * A story whose headline is already there is updated and moves to the top, instead of appearing twice.
 */

declare(strict_types=1);

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("publish.php must be run from the command line.\n");
}
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/lib.php';
require_once __DIR__ . '/seed.php';

try {
    $pdo = db();
    if (($argv[1] ?? '') === 'refresh') {
        $newest = $pdo->query('SELECT MAX(created_at) FROM articles WHERE starter = 1')->fetchColumn();
        $late = $newest ? time() - 2 * 3600 - (int) $newest : 0;
        if ($late > 3600) {
            $pdo->prepare('UPDATE articles SET created_at = created_at + ?, updated_at = updated_at + ? WHERE starter = 1')->execute([$late, $late]);
        }
        exit(0);
    }
    $in = json_decode((string) stream_get_contents(STDIN), true, 8, JSON_THROW_ON_ERROR);
    foreach ($in['news'] as $a) {
        publish($pdo, $a);
    }
    echo count($in['news']) . " published\n";
} catch (Throwable $e) {
    fwrite(STDERR, $e->getMessage() . "\n");
    exit(1);
}

function publish(PDO $pdo, array $a): void
{
    $title = trim((string) $a['title']);
    if ($title === '') {
        throw new RuntimeException('a story needs a headline');
    }
    $category = in_array($a['category'] ?? '', CATEGORIES, true) ? $a['category'] : CATEGORIES[0];
    $body = trim((string) ($a['body'] ?? ''));
    $summary = trim((string) ($a['summary'] ?? ''));
    $byline = trim((string) ($a['byline'] ?? '')) ?: 'Things reporter';
    $now = time();

    $same = $pdo->prepare('SELECT id FROM articles WHERE title = ? LIMIT 1');
    $same->execute([$title]);
    if ($id = $same->fetchColumn()) {
        $pdo->prepare('UPDATE articles SET category = ?, summary = ?, body = ?, byline = ?, published = 1, starter = 0, created_at = ?, updated_at = ? WHERE id = ?')
            ->execute([$category, $summary, $body, $byline, $now, $now, $id]);
        return;
    }
    $picture = 'uploads/story-' . slugify($category) . '.svg';
    if (!is_file(__DIR__ . '/' . $picture)) {
        things_write_hero(__DIR__ . '/' . $picture, $category);
    }
    $pdo->prepare(
        'INSERT INTO articles(slug, title, category, summary, body, image, byline, published, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, 1, ?, ?)'
    )->execute([unique_slug($pdo, slugify($title)), $title, $category, $summary, $body, $picture, $byline, $now, $now]);
}
