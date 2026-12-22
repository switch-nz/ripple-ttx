<?php
/**
 * Exercise account importer.
 *
 * Loads a scenario's organisations (accounts, profiles and pre-incident posts)
 * from data/social-seed.json into this platform's database. The same file ships
 * in all three apps. data/social-seed.example.json shows the format.
 *
 *   php import-exercise.php                 import (safe to re-run)
 *   php import-exercise.php --regenerate-passwords
 *                                           issue fresh passwords, rewrite
 *                                           data/credentials.csv, then import
 *   php import-exercise.php --quiet         suppress per-row output
 *
 * Re-running is idempotent: accounts are updated in place and a post is only
 * inserted if that author has no post with the same timestamp.
 */

declare(strict_types=1);

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("import-exercise.php must be run from the command line.\n");
}

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/lib.php';

/* ------------------------------------------------------------------ *
 * Settings
 * ------------------------------------------------------------------ */

/* Timezone used to interpret the pack's "2026-06-15 13:26:00" timestamps.
 * Set this to the facilitation timezone if you want the clock times shown in
 * the apps to match the times printed in the seed pack. */
const EXERCISE_TZ = 'UTC';

/* Logo colour for an organisation with no entry in the data file's "colours". */
const DEFAULT_COLOUR = '#44546a';

$opts     = $argv ?? [];
$regen    = in_array('--regenerate-passwords', $opts, true);
$quiet    = in_array('--quiet', $opts, true);

function say(string $msg): void
{
    global $quiet;
    if (!$quiet) {
        echo $msg . "\n";
    }
}

/* ------------------------------------------------------------------ *
 * Helpers
 * ------------------------------------------------------------------ */

function exercise_ts(string $s): int
{
    $tz = new DateTimeZone(EXERCISE_TZ);
    $d = DateTime::createFromFormat('Y-m-d H:i:s', $s, $tz);
    if ($d === false) {
        $d = DateTime::createFromFormat('Y-m-d', $s, $tz);
        if ($d === false) {
            return time();
        }
        $d->setTime(9, 0, 0);
    }
    return $d->getTimestamp();
}

/**
 * Generate an organisation's logo as a flat SVG. The data file holds no images,
 * so every account gets a deterministic placeholder: a roundel in its own
 * colour carrying its abbreviation. Replace the file in uploads/ to swap in
 * real artwork without touching the database.
 */
function write_crest(string $path, string $abbr, string $colour, string $caption): void
{
    $a = htmlspecialchars($abbr, ENT_QUOTES);
    $c = htmlspecialchars(mb_strtoupper(mb_substr($caption, 0, 20)), ENT_QUOTES);
    // The colour goes into SVG markup, so accept only a plain hex value.
    if (!preg_match('/^#[0-9a-fA-F]{6}$/', $colour)) {
        $colour = DEFAULT_COLOUR;
    }
    $size = strlen($abbr) >= 4 ? 96 : 124;
    $svg = '<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">'
        . '<rect width="512" height="512" fill="' . $colour . '"/>'
        . '<circle cx="256" cy="256" r="212" fill="none" stroke="#ffffff" stroke-opacity="0.55" stroke-width="10"/>'
        . '<circle cx="256" cy="256" r="192" fill="none" stroke="#ffffff" stroke-opacity="0.25" stroke-width="4"/>'
        . '<path d="M256 74 l16 34 37 6 -27 26 7 37 -33 -18 -33 18 7 -37 -27 -26 37 -6 z" '
        . 'fill="#ffffff" fill-opacity="0.85"/>'
        . '<text x="256" y="268" font-family="Georgia, \'Times New Roman\', serif" font-size="' . $size . '" '
        . 'font-weight="bold" fill="#ffffff" text-anchor="middle" dominant-baseline="central">' . $a . '</text>'
        . '<text x="256" y="392" font-family="Arial, Helvetica, sans-serif" font-size="30" '
        . 'letter-spacing="5" fill="#ffffff" fill-opacity="0.8" text-anchor="middle">' . $c . '</text>'
        . '</svg>';
    @file_put_contents($path, $svg);
}

/** Short organisation code. */
function org_code(array $a): string
{
    $code = (string) ($a['org'] ?? '');
    return strtoupper((string) preg_replace('/[^A-Za-z0-9]/', '', $code !== '' ? $code : (string) $a['username']));
}

function read_credentials(string $path): array
{
    $out = [];
    if (!is_file($path)) {
        return $out;
    }
    $fh = fopen($path, 'r');
    if ($fh === false) {
        return $out;
    }
    $head = fgetcsv($fh);
    if ($head === false) {
        fclose($fh);
        return $out;
    }
    $head = array_map(fn($h) => strtolower(trim((string) $h)), $head);
    while (($row = fgetcsv($fh)) !== false) {
        if (count($row) === 1 && trim((string) $row[0]) === '') {
            continue;
        }
        $r = array_combine(array_slice($head, 0, count($row)), $row);
        if (!empty($r['username'])) {
            $out[(string) $r['username']] = (string) ($r['password'] ?? '');
        }
    }
    fclose($fh);
    return $out;
}

function write_credentials(string $path, array $accounts): void
{
    $fh = fopen($path, 'w');
    if ($fh === false) {
        return;
    }
    fputcsv($fh, ['org', 'username', 'email', 'password', 'display_name']);
    foreach ($accounts as $a) {
        fputcsv($fh, [org_code($a), $a['username'], $a['email'],
                      $a['password'], $a['display_name']]);
    }
    fclose($fh);
}

function random_password(): string
{
    $a = ['Coral','Harbour','Lagoon','Basalt','Trade','Monsoon','Reef','Anchor',
          'Beacon','Current','Mangrove','Summit','Cyclone','Frigate','Tidal','Palm'];
    $b = ['Kestrel','Compass','Lantern','Marlin','Quarry','Signal','Verandah','Thistle',
          'Osprey','Pontoon','Rampart','Windward','Cascade','Petrel','Bramble','Halyard'];
    return $a[random_int(0, count($a) - 1)] . '-'
         . $b[random_int(0, count($b) - 1)] . '-'
         . random_int(2000, 9899);
}

/* ------------------------------------------------------------------ *
 * Import
 * ------------------------------------------------------------------ */

try {
    $pdo = db();

    $dataDir = __DIR__ . '/data';
    $seedFile = $dataDir . '/social-seed.json';
    if (!is_file($seedFile)) {
        throw new RuntimeException("no exercise data: copy data/social-seed.example.json to "
            . "data/social-seed.json and edit it, or copy in your own exercise's data folder");
    }
    $seed = json_decode((string) file_get_contents($seedFile), true);
    if (!is_array($seed) || empty($seed['accounts'])) {
        throw new RuntimeException("could not parse $seedFile");
    }

    $scenario = (string) ($seed['name'] ?? $seed['nation'] ?? 'Exercise');
    $tagline  = (string) ($seed['tagline'] ?? '');
    $colours  = is_array($seed['colours'] ?? null) ? $seed['colours'] : [];

    say("$scenario import — platform: " . PLATFORM_NAME);

    /* Login matches usernames case-insensitively (LOWER(username)), so collation
     * no longer affects sign-in. This check is informational only: a
     * case-sensitive column can still cause surprises elsewhere, so note it. */
    $coll = $pdo->query(
        "SELECT collation_name FROM information_schema.columns
         WHERE table_schema = DATABASE() AND table_name = 'users'
           AND column_name = 'username'"
    )->fetch();
    $collation = $coll ? (string) ($coll['collation_name'] ?? '') : '';
    $caseSensitive = $collation !== ''
        && (substr($collation, -4) === '_bin' || substr($collation, -3) === '_cs');
    if ($caseSensitive) {
        say("  WARNING: users.username uses a case-sensitive collation ($collation).");
        say("           Mixed-case handles may fail to log in. Consider:");
        say("           ALTER TABLE users MODIFY username VARCHAR(191) "
            . "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL;");
    }

    /* ---- credentials: reuse the issued passwords unless asked to reissue --- */
    $credFile = $dataDir . '/credentials.csv';
    $existing = $regen ? [] : read_credentials($credFile);
    $used = [];
    foreach ($seed['accounts'] as &$acct) {
        $u = (string) $acct['username'];
        $pw = $existing[$u] ?? '';
        if ($pw === '') {
            do {
                $pw = random_password();
            } while (isset($used[$pw]));
        }
        $used[$pw] = true;
        $acct['password'] = $pw;
    }
    unset($acct);
    if ($regen || !is_file($credFile)) {
        write_credentials($credFile, $seed['accounts']);
        say("  credentials written to data/credentials.csv");
    }

    /* ---- crests ------------------------------------------------------ */
    $updir = upload_dir();
    if (!is_dir($updir) && !@mkdir($updir, 0775, true) && !is_dir($updir)) {
        throw new RuntimeException('cannot create uploads directory');
    }
    $crest = [];
    foreach ($seed['accounts'] as $a) {
        $abbr = org_code($a);
        $file = 'crest-' . strtolower($abbr) . '.svg';
        if (!is_file($updir . '/' . $file)) {
            write_crest($updir . '/' . $file, $abbr, (string) ($colours[$abbr] ?? DEFAULT_COLOUR), $scenario);
        }
        $crest[$abbr] = 'uploads/' . $file;
    }
    say("  logos ready: " . count($crest));

    /* ---- profiles indexed by username -------------------------------- */
    $profiles = [];
    foreach (($seed['profiles'] ?? []) as $p) {
        $profiles[(string) $p['username']] = $p;
    }

    $isCompanyPlatform = (PLATFORM_EDGE === 'connect');

    /* ---- accounts ----------------------------------------------------- */
    $userIds = [];
    $companyIds = [];
    $created = 0;
    $updated = 0;

    foreach ($seed['accounts'] as $a) {
        $username = (string) $a['username'];
        $abbr     = org_code($a);
        $prof     = $profiles[$username] ?? [];
        $about    = (string) ($prof['about'] ?? '');
        $location = (string) ($prof['location'] ?? '');
        $website  = (string) ($prof['website'] ?? '');
        $verified = (strtolower((string) ($a['verified'] ?? '')) === 'yes') ? 1 : 0;
        $joined   = exercise_ts((string) ($a['created'] ?? '2024-01-15'));
        $followers = (int) ($prof['followers'] ?? 0);

        // On the company platform the follower base belongs to the page, not
        // the staff login that administers it.
        $userFollowers = $isCompanyPlatform ? 0 : $followers;

        $stmt = $pdo->prepare("SELECT * FROM users WHERE username = ?");
        $stmt->execute([$username]);
        $existingUser = $stmt->fetch();

        if ($existingUser) {
            $stmt = $pdo->prepare(
                "UPDATE users SET display_name=?, pw_hash=?, bio=?, headline=?, location=?,
                        company=?, avatar=?, email=?, website=?, verified=?,
                        baseline_followers=?, created_at=? WHERE id=?"
            );
            $stmt->execute([
                (string) $a['display_name'], hash_password((string) $a['password']),
                $about, $about, $location, $abbr, $crest[$abbr] ?? null,
                (string) $a['email'], $website, $verified, $userFollowers, $joined,
                (int) $existingUser['id'],
            ]);
            $uid = (int) $existingUser['id'];
            $updated++;
        } else {
            $stmt = $pdo->prepare(
                "INSERT INTO users(username, display_name, pw_hash, bio, headline, location,
                                   company, avatar_color, avatar, email, website, verified,
                                   baseline_followers, is_admin, created_at)
                 VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)"
            );
            $stmt->execute([
                $username, (string) $a['display_name'], hash_password((string) $a['password']),
                $about, $about, $location, $abbr,
                (string) ($colours[$abbr] ?? DEFAULT_COLOUR), $crest[$abbr] ?? null,
                (string) $a['email'], $website, $verified, $userFollowers, $joined,
            ]);
            $uid = (int) $pdo->lastInsertId();
            $created++;
        }
        $userIds[$username] = $uid;

        /* ---- LinkUp: the organisation is a company page owned by that login --- */
        if ($isCompanyPlatform) {
            $slug = (string) ($prof['page_slug'] ?? slugify((string) $a['display_name']));
            $name = (string) ($prof['display_name'] ?? $a['display_name']);
            $industry = (string) ($prof['category'] ?? 'Organisation');

            $stmt = $pdo->prepare("SELECT * FROM companies WHERE slug = ?");
            $stmt->execute([$slug]);
            $co = $stmt->fetch();
            if ($co) {
                $stmt = $pdo->prepare(
                    "UPDATE companies SET name=?, industry=?, tagline=?, about=?, logo=?,
                            location=?, website=?, owner_id=?, verified=?,
                            baseline_followers=?, created_at=? WHERE id=?"
                );
                $stmt->execute([
                    $name, $industry, $tagline, $about,
                    $crest[$abbr] ?? null, $location, $website, $uid, $verified,
                    $followers, $joined, (int) $co['id'],
                ]);
                $cid = (int) $co['id'];
            } else {
                $stmt = $pdo->prepare(
                    "INSERT INTO companies(slug, name, industry, tagline, about, logo,
                                           location, website, owner_id, verified,
                                           baseline_followers, created_at)
                     VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                );
                $stmt->execute([
                    $slug, $name, $industry, $tagline, $about,
                    $crest[$abbr] ?? null, $location, $website, $uid, $verified,
                    $followers, $joined,
                ]);
                $cid = (int) $pdo->lastInsertId();
            }
            $companyIds[$username] = $cid;
            $pdo->prepare(
                "INSERT IGNORE INTO company_followers(user_id, company_id, created_at)
                 VALUES(?, ?, ?)"
            )->execute([$uid, $cid, $joined]);
        }
    }
    say("  accounts: $created created, $updated updated");

    /* ---- posts -------------------------------------------------------- */
    $inserted = 0;
    $skipped = 0;
    foreach (($seed['posts'] ?? []) as $p) {
        $username = (string) $p['username'];
        if (!isset($userIds[$username])) {
            continue;
        }
        $uid = $userIds[$username];
        $cid = $companyIds[$username] ?? null;
        $ts = exercise_ts((string) $p['posted_at']);
        $body = (string) $p['body'];
        if (mb_strlen($body) > PLATFORM_MAX_LEN) {
            $body = mb_substr($body, 0, PLATFORM_MAX_LEN);
        }

        // Idempotency: one post per author per timestamp.
        $stmt = $pdo->prepare(
            "SELECT id FROM posts WHERE user_id = ? AND created_at = ? AND reply_to IS NULL"
        );
        $stmt->execute([$uid, $ts]);
        if ($stmt->fetch()) {
            $skipped++;
            continue;
        }

        $stmt = $pdo->prepare(
            "INSERT INTO posts(user_id, company_id, content, created_at,
                               baseline_likes, baseline_comments, baseline_shares)
             VALUES(?, ?, ?, ?, ?, ?, ?)"
        );
        $stmt->execute([
            $uid, $cid, $body, $ts,
            (int) ($p['likes'] ?? 0), (int) ($p['comments'] ?? 0), (int) ($p['shares'] ?? 0),
        ]);
        $inserted++;
    }
    say("  posts: $inserted inserted, $skipped already present");

    say("Done. Credentials are in data/credentials.csv (facilitator only).");
} catch (Throwable $e) {
    fwrite(STDERR, "Import failed: " . $e->getMessage() . "\n");
    exit(1);
}
