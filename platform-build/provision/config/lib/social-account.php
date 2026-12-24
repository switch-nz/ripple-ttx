<?php
/**
 * The exercise organisation's own account on one social site, for the team to use.
 * Run by ripple-teams, as www-data:  php social-account.php <site folder>   with JSON on standard input.
 * The account is made if it isn't there, and otherwise only gets its password back.
 */
declare(strict_types=1);
if (PHP_SAPI !== 'cli') {
    exit(1);
}
$a = json_decode((string) stream_get_contents(STDIN), true, 8, JSON_THROW_ON_ERROR);
putenv('DB_USER=' . $a['db_user']);
putenv('DB_PASS=' . $a['db_pass']);
require $argv[1] . '/config.php';
require $argv[1] . '/lib.php';
$pdo = db();

if ($a['before']) {  // a different exercise's organisation
    $pdo->prepare('DELETE c FROM companies c JOIN users u ON u.id = c.owner_id WHERE u.username = ? AND u.is_admin = 0')->execute([$a['before']]);
    $pdo->prepare('DELETE FROM users WHERE username = ? AND is_admin = 0')->execute([$a['before']]);
}
$find = $pdo->prepare('SELECT id, pw_hash, is_admin FROM users WHERE username = ?');
$find->execute([$a['username']]);
$user = $find->fetch();
if ($user) {
    if ($user['is_admin']) {
        throw new RuntimeException('that name belongs to an administrator');
    }
    $id = (int) $user['id'];
    if (!verify_password($a['password'], $user['pw_hash'])) {
        $pdo->prepare('UPDATE users SET pw_hash = ? WHERE id = ?')->execute([hash_password($a['password']), $id]);
        $pdo->prepare('DELETE FROM sessions WHERE user_id = ?')->execute([$id]);
    }
} else {
    $pdo->prepare('INSERT INTO users(username, display_name, pw_hash, bio, headline, avatar_color, website, verified, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, 1, ?)')
        ->execute([$a['username'], $a['name'], hash_password($a['password']), $a['about'], $a['about'], '#1668a8', $a['website'], time() - 400 * 86400]);
    $id = (int) $pdo->lastInsertId();
}
if (PLATFORM_EDGE === 'connect') {  // LinkUp: a company page that the account runs
    $mine = $pdo->prepare('SELECT 1 FROM companies WHERE owner_id = ?');
    $mine->execute([$id]);
    if (!$mine->fetch()) {
        $slug = company_unique_slug($pdo, slugify($a['name']));
        $pdo->prepare("INSERT INTO companies(slug, name, industry, tagline, about, website, owner_id, created_at) VALUES(?, ?, 'Organisation', ?, ?, ?, ?, ?)")
            ->execute([$slug, $a['name'], $a['about'], $a['about'], $a['website'], $id, time() - 400 * 86400]);
    }
}
