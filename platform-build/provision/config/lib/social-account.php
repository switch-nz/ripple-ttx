<?php
/**
 * The exercise organisation's own accounts on one social site: one for each team, or one for a single group.
 * Run by ripple-teams, as www-data:  php social-account.php <site folder>   with JSON on standard input.
 * An account is made if it isn't there, and otherwise only gets its password back. The ones named in "remove" go first,
 * with everything they posted and the replies to it.
 *
 * A new account gets the organisation's default posts, from the site's world.php. Organisations nobody is playing have
 * ordinary accounts, so they're made here too. While teams play one, its ordinary account goes and each team's takes its place.
 */
declare(strict_types=1);
if (PHP_SAPI !== 'cli') {
    exit(1);
}
$in = json_decode((string) stream_get_contents(STDIN), true, 8, JSON_THROW_ON_ERROR);
putenv('DB_USER=' . $in['db_user']);
putenv('DB_PASS=' . $in['db_pass']);
putenv('DEMO_PASSWORD=' . ($in['demo_pass'] ?: bin2hex(random_bytes(12))));
require $argv[1] . '/config.php';
require $argv[1] . '/lib.php';
require $argv[1] . '/world.php';
$pdo = db();

$played = array_column($in['accounts'], 'organisation');
foreach (array_unique([...$in['remove'], ...array_diff($played, array_column($in['accounts'], 'username'))]) as $name) {
    $pdo->prepare('DELETE r FROM posts r JOIN posts p ON p.id = r.reply_to JOIN users u ON u.id = p.user_id WHERE u.username = ? AND u.is_admin = 0')->execute([$name]);
    $pdo->prepare('DELETE c FROM companies c JOIN users u ON u.id = c.owner_id WHERE u.username = ? AND u.is_admin = 0')->execute([$name]);
    $pdo->prepare('DELETE FROM users WHERE username = ? AND is_admin = 0')->execute([$name]);
}
foreach ($in['accounts'] as $i => $a) {
    make_account($pdo, $a, $i, count($in['accounts']));
}
$there = $pdo->query('SELECT LOWER(username) FROM users')->fetchAll(PDO::FETCH_COLUMN);
foreach (array_diff(array_keys(world()['organisations']), $played, $there) as $name) {
    world_organisation($pdo, $name, $name);
}
world_replies($pdo);

function make_account(PDO $pdo, array $a, int $part, int $parts): void
{
    $find = $pdo->prepare('SELECT id, pw_hash, is_admin FROM users WHERE username = ?');
    $find->execute([$a['username']]);
    if (!$find->fetch()) {
        world_organisation($pdo, $a['username'], $a['organisation'], ['name' => $a['name'], 'about' => $a['about'], 'website' => $a['website']], $part, $parts);
    }
    $find->execute([$a['username']]);
    $user = $find->fetch();
    if ($user['is_admin']) {
        throw new RuntimeException('that name belongs to an administrator');
    }
    $id = (int) $user['id'];
    if (!verify_password($a['password'], $user['pw_hash'])) {
        $pdo->prepare('UPDATE users SET pw_hash = ? WHERE id = ?')->execute([hash_password($a['password']), $id]);
        $pdo->prepare('DELETE FROM sessions WHERE user_id = ?')->execute([$id]);
    }
    if (PLATFORM_EDGE === 'connect') {  // LinkUp: a company page that the account runs
        world_page($pdo, $id, ['name' => $a['name'], 'about' => $a['about'], 'website' => $a['website'], 'industry' => 'Organisation', 'location' => '', 'followers' => 0]);
    }
}
