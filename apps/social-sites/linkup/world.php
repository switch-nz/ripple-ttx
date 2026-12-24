<?php
/**
 * The pretend region's people and organisations, and what they posted before the exercise, from data/world.json.
 * This file is identical on all three sites. seed.php calls it, so a reset puts everything back.
 * Default posts are marked "starter" in the database: world_refresh() keeps them looking recent.
 */

declare(strict_types=1);

function world(): array
{
    static $world = null;
    if ($world === null) {
        $world = json_decode((string) file_get_contents(__DIR__ . '/data/world.json'), true, 16, JSON_THROW_ON_ERROR);
    }
    return $world;
}

/** Everyone, with their posts. */
function world_seed(PDO $pdo): void
{
    $now = time();
    foreach (world()['people'] as $p) {
        $id = world_account($pdo, $p['username'], $p);
        foreach ($p['posts'] as $post) {
            world_post($pdo, $id, null, $post, $now);
        }
    }
    foreach (array_keys(world()['organisations']) as $name) {
        world_organisation($pdo, $name, $name);
    }
    world_replies($pdo);
}

/**
 * An organisation's account and its default posts. $name is the account, and $which is the organisation in world.json.
 * Teams that play the same organisation each get different posts from it: $part of $parts.
 */
function world_organisation(PDO $pdo, string $name, string $which, array $about = [], int $part = 0, int $parts = 1): int
{
    $known = world()['organisations'][$which] ?? [];
    $o = array_filter($about, fn($v) => $v !== '') + $known + ['name' => $name, 'about' => '', 'website' => '', 'color' => '#1668a8',
        'followers' => 0, 'industry' => 'Organisation', 'location' => ''];
    // Its own description suits a social site better than the one-line note about its website
    $o['about'] = $known['about'] ?? $o['about'];
    $id = world_account($pdo, $name, $o + ['verified' => true]);
    $page = PLATFORM_EDGE === 'connect' ? world_page($pdo, $id, $o) : null;

    $posts = $known['posts'] ?? world()['anyone'];
    $each = $parts > 1 ? max(1, intdiv(count($posts), $parts)) : count($posts);
    $now = time();
    for ($i = 0; $i < min($each, count($posts)); $i++) {
        world_post($pdo, $id, $page, $posts[($part * $each + $i) % count($posts)], $now);
    }
    return $id;
}

function world_account(PDO $pdo, string $username, array $a): int
{
    static $hash = null;  // slow to make on purpose, so make it once
    $hash ??= password_hash(getenv('DEMO_PASSWORD') ?: 'password', PASSWORD_DEFAULT);
    $find = $pdo->prepare('SELECT id FROM users WHERE username = ?');
    $find->execute([$username]);
    if ($id = $find->fetchColumn()) {
        return (int) $id;
    }
    $pdo->prepare(
        'INSERT INTO users(username, display_name, pw_hash, bio, headline, location, website, avatar_color, verified, baseline_followers, created_at)
         VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
    )->execute([$username, $a['name'], $a['hash'] ?? $hash, $a['about'] ?? '', mb_substr($a['about'] ?? '', 0, 250), $a['location'] ?? '', $a['website'] ?? '',
        $a['color'] ?? '#1668a8', empty($a['verified']) ? 0 : 1, (int) ($a['followers'] ?? 0), time() - 400 * 86400]);
    return (int) $pdo->lastInsertId();
}

/** LinkUp: the company page that an account runs. */
function world_page(PDO $pdo, int $owner, array $o): int
{
    $find = $pdo->prepare('SELECT id FROM companies WHERE owner_id = ? ORDER BY id LIMIT 1');
    $find->execute([$owner]);
    if ($id = $find->fetchColumn()) {
        return (int) $id;
    }
    $pdo->prepare(
        'INSERT INTO companies(slug, name, industry, tagline, about, location, website, owner_id, verified, baseline_followers, created_at)
         VALUES(?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)'
    )->execute([company_unique_slug($pdo, slugify($o['name'])), $o['name'], $o['industry'], mb_substr($o['about'], 0, 250), $o['about'], $o['location'],
        $o['website'], $owner, (int) $o['followers'], time() - 400 * 86400]);
    return (int) $pdo->lastInsertId();
}

function world_post(PDO $pdo, int $user, ?int $page, array $p, int $now): void
{
    $pdo->prepare(
        'INSERT INTO posts(user_id, company_id, content, created_at, baseline_likes, baseline_comments, baseline_shares, starter) VALUES(?, ?, ?, ?, ?, ?, ?, 1)'
    )->execute([$user, $page, $p['text'], $now - (int) ($p['hours'] * 3600), $p['likes'] ?? 0, $p['comments'] ?? 0, $p['shares'] ?? 0]);
}

/** The replies to default posts, once everyone who wrote one has an account. */
function world_replies(PDO $pdo): void
{
    $find = $pdo->prepare('SELECT id, user_id, created_at FROM posts WHERE content = ? AND starter = 1 AND reply_to IS NULL');
    $who = $pdo->prepare('SELECT id FROM users WHERE username = ?');
    $there = $pdo->prepare('SELECT 1 FROM posts WHERE reply_to = ? AND user_id = ? AND content = ?');
    $add = $pdo->prepare('INSERT INTO posts(user_id, content, reply_to, created_at, starter) VALUES(?, ?, ?, ?, 1)');
    foreach (array_merge(world()['people'], array_values(world()['organisations'])) as $e) {
        foreach ($e['posts'] as $p) {
            if (empty($p['replies'])) {
                continue;
            }
            $find->execute([$p['text']]);
            foreach ($find->fetchAll() as $post) {
                foreach ($p['replies'] as $i => $r) {
                    $who->execute([$r['from']]);
                    $from = $who->fetchColumn();
                    if (!$from) {
                        continue;
                    }
                    $there->execute([$post['id'], $from, $r['text']]);
                    if (!$there->fetchColumn()) {
                        $add->execute([$from, $r['text'], $post['id'], min(time(), $post['created_at'] + 1500 * ($i + 1))]);
                    }
                }
            }
        }
    }
}

/** Moves the default posts forward in time, so they look as recent as they did just after a reset. */
function world_refresh(PDO $pdo): void
{
    $newest = $pdo->query('SELECT MAX(created_at) FROM posts WHERE starter = 1')->fetchColumn();
    $late = $newest ? time() - (int) $newest : 0;
    if ($late > 3600) {
        $pdo->prepare('UPDATE posts SET created_at = created_at + ? WHERE starter = 1')->execute([$late]);
    }
}
