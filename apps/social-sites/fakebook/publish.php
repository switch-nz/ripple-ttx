<?php
/**
 * Puts an exercise's posts on this site. Run by the control panel, through ripple-social:
 *
 *   php publish.php            with JSON on standard input: {"posts": [{"name": "Nell Baxter", "text": "...", "likes": 12}]}
 *   php publish.php refresh    makes the default posts look recent, when an exercise starts
 *
 * "name" is who posts it. An account is made if there isn't one yet; "about" describes a new one.
 * likes, comments and shares are optional. A post that's already there moves to the top instead of appearing twice.
 * This file is identical on all three sites.
 */

declare(strict_types=1);

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("publish.php must be run from the command line.\n");
}
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/lib.php';
require_once __DIR__ . '/world.php';

const COLOURS = ['#0a66c2', '#e0245e', '#17803d', '#794bc4', '#c2410c', '#0b7285', '#8a1c46'];

try {
    $pdo = db();
    if (($argv[1] ?? '') === 'refresh') {
        world_refresh($pdo);
        exit(0);
    }
    $in = json_decode((string) stream_get_contents(STDIN), true, 8, JSON_THROW_ON_ERROR);
    foreach ($in['posts'] as $p) {
        publish($pdo, $p);
    }
    echo count($in['posts']) . " posted\n";
} catch (Throwable $e) {
    fwrite(STDERR, $e->getMessage() . "\n");
    exit(1);
}

function publish(PDO $pdo, array $p): void
{
    $name = trim((string) $p['name']);
    $text = trim((string) $p['text']);
    if ($name === '' || $text === '') {
        throw new RuntimeException('a post needs a name and some text');
    }
    if (mb_strlen($text) > PLATFORM_MAX_LEN) {
        throw new RuntimeException('a post here can have ' . PLATFORM_MAX_LEN . ' characters, and this one has ' . mb_strlen($text));
    }
    $user = author($pdo, $name, $p);
    $same = $pdo->prepare('SELECT id FROM posts WHERE user_id = ? AND content = ? AND reply_to IS NULL LIMIT 1');
    $same->execute([$user, $text]);
    if ($id = $same->fetchColumn()) {
        $pdo->prepare('UPDATE posts SET created_at = ? WHERE id = ?')->execute([time(), $id]);
        return;
    }
    $n = fn(string $k): int => max(0, min(9999999, (int) ($p[$k] ?? 0)));
    $pdo->prepare('INSERT INTO posts(user_id, content, created_at, baseline_likes, baseline_comments, baseline_shares) VALUES(?, ?, ?, ?, ?, ?)')
        ->execute([$user, $text, time(), $n('likes'), $n('comments'), $n('shares')]);
}

/** The account with this name. The oldest wins, so a participant can't take a character's name and get its posts. */
function author(PDO $pdo, string $name, array $p): int
{
    $find = $pdo->prepare('SELECT id FROM users WHERE display_name = ? AND is_admin = 0 ORDER BY id LIMIT 1');
    $find->execute([$name]);
    if ($id = $find->fetchColumn()) {
        return (int) $id;
    }
    $plain = strtolower(trim((string) preg_replace('/[^A-Za-z0-9]+/', '_', $name), '_')) ?: 'someone';
    if (!preg_match('/^[a-z]/', $plain)) {
        $plain = 'the_' . $plain;
    }
    $taken = $pdo->prepare('SELECT 1 FROM users WHERE username = ?');
    for ($i = 1, $username = $plain; ; $username = $plain . '_' . ++$i) {
        $taken->execute([$username]);
        if (!$taken->fetchColumn()) {
            break;
        }
    }
    return world_account($pdo, $username, [
        'name' => $name, 'about' => (string) ($p['about'] ?? ''), 'color' => COLOURS[crc32($name) % count(COLOURS)], 'followers' => 40 + crc32($name) % 900,
    ]);
}
