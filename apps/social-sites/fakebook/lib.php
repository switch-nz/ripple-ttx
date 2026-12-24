<?php
/**
 * Shared library for a single social-media training platform (PHP + MySQL/MariaDB).
 *
 * Each platform (why / Fakebook / LinkUp) is deployed as its own independent
 * application directory with its own database. This file is identical across all
 * three; only config.php and seed.php differ per platform.
 *
 * No frameworks, no Composer, no external dependencies — just PHP with PDO.
 */

declare(strict_types=1);

require_once __DIR__ . '/config.php';

/* ------------------------------------------------------------------ *
 * Database
 * ------------------------------------------------------------------ */

function db(): PDO
{
    static $pdo = null;
    if ($pdo !== null) {
        return $pdo;
    }
    $dsn = sprintf(
        'mysql:host=%s;port=%d;dbname=%s;charset=utf8mb4',
        DB_HOST,
        DB_PORT,
        DB_NAME
    );
    $pdo = new PDO($dsn, DB_USER, DB_PASS, [
        PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES   => false,
    ]);
    ensure_schema($pdo);
    return $pdo;
}

/**
 * Create a PDO connection to the server WITHOUT selecting a database.
 * Used by setup.php to create the database itself.
 */
function db_server(): PDO
{
    $dsn = sprintf('mysql:host=%s;port=%d;charset=utf8mb4', DB_HOST, DB_PORT);
    return new PDO($dsn, DB_USER, DB_PASS, [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
    ]);
}

/**
 * Add a column if it is missing, tolerating any failure.
 *
 * Migrations run inside ensure_schema() on every request. A migration that
 * throws (missing ALTER privilege, strict mode, an already-present column that
 * SHOW COLUMNS somehow missed) must not be allowed to abort ensure_schema and
 * turn every subsequent API call — including login — into a 500. Every caller
 * of these columns uses a null-coalescing fallback, so skipping one is safe.
 */
function add_column(PDO $pdo, string $table, string $col, string $definition): void
{
    try {
        $found = $pdo->query(
            "SHOW COLUMNS FROM `$table` LIKE " . $pdo->quote($col)
        )->fetch();
        if (!$found) {
            $pdo->exec("ALTER TABLE `$table` ADD COLUMN `$col` $definition");
        }
    } catch (PDOException $e) {
        // Non-fatal by design — see the doc comment above.
    }
}

function ensure_schema(PDO $pdo): void
{
    static $done = false;
    if ($done) {
        return;
    }
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS settings (
            `key`   VARCHAR(191) NOT NULL PRIMARY KEY,
            `value` TEXT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS users (
            id           INT AUTO_INCREMENT PRIMARY KEY,
            username     VARCHAR(191) NOT NULL,
            display_name VARCHAR(191) NOT NULL,
            pw_hash      VARCHAR(255) NOT NULL,
            bio          TEXT,
            headline     VARCHAR(255) NOT NULL DEFAULT '',
            location     VARCHAR(255) NOT NULL DEFAULT '',
            company      VARCHAR(255) NOT NULL DEFAULT '',
            avatar_color VARCHAR(16)  NOT NULL DEFAULT '#1d9bf0',
            avatar       VARCHAR(255) NULL,
            is_admin     TINYINT      NOT NULL DEFAULT 0,
            created_at   BIGINT       NOT NULL,
            UNIQUE KEY uniq_username (username)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS posts (
            id         INT AUTO_INCREMENT PRIMARY KEY,
            user_id    INT NOT NULL,
            company_id INT NULL,
            content    TEXT NOT NULL,
            image      VARCHAR(255) NULL,
            reply_to   INT NULL,
            created_at BIGINT NOT NULL,
            KEY idx_posts_reply (reply_to),
            KEY idx_posts_user (user_id),
            KEY idx_posts_company (company_id),
            CONSTRAINT fk_posts_user FOREIGN KEY (user_id)
                REFERENCES users(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS likes (
            user_id    INT NOT NULL,
            post_id    INT NOT NULL,
            created_at BIGINT NOT NULL,
            PRIMARY KEY (user_id, post_id),
            CONSTRAINT fk_likes_user FOREIGN KEY (user_id)
                REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_likes_post FOREIGN KEY (post_id)
                REFERENCES posts(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS edges (
            follower_id INT NOT NULL,
            followee_id INT NOT NULL,
            created_at  BIGINT NOT NULL,
            PRIMARY KEY (follower_id, followee_id),
            CONSTRAINT fk_edges_follower FOREIGN KEY (follower_id)
                REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_edges_followee FOREIGN KEY (followee_id)
                REFERENCES users(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS sessions (
            token      VARCHAR(191) NOT NULL PRIMARY KEY,
            user_id    INT NOT NULL,
            created_at BIGINT NOT NULL,
            CONSTRAINT fk_sessions_user FOREIGN KEY (user_id)
                REFERENCES users(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS companies (
            id         INT AUTO_INCREMENT PRIMARY KEY,
            slug       VARCHAR(200) NOT NULL UNIQUE,
            name       VARCHAR(200) NOT NULL,
            industry   VARCHAR(120) NOT NULL DEFAULT '',
            tagline    VARCHAR(255) NOT NULL DEFAULT '',
            about      TEXT,
            logo       VARCHAR(255) NULL,
            location   VARCHAR(255) NOT NULL DEFAULT '',
            website    VARCHAR(255) NOT NULL DEFAULT '',
            owner_id   INT NULL,
            created_at BIGINT NOT NULL,
            CONSTRAINT fk_companies_owner FOREIGN KEY (owner_id)
                REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS company_followers (
            user_id    INT NOT NULL,
            company_id INT NOT NULL,
            created_at BIGINT NOT NULL,
            PRIMARY KEY (user_id, company_id),
            CONSTRAINT fk_cf_user FOREIGN KEY (user_id)
                REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_cf_company FOREIGN KEY (company_id)
                REFERENCES companies(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );

    // Default setting: registration open.
    $stmt = $pdo->prepare(
        "INSERT IGNORE INTO settings(`key`, `value`) VALUES('registration_open', '1')"
    );
    $stmt->execute();

    // Column migrations. Each is optional: the app reads every one of these
    // columns with a null-coalescing fallback, so a migration that cannot run
    // (e.g. the DB user lacks ALTER, or strict mode rejects a default) must
    // degrade quietly rather than turn every request into a 500. add_column()
    // therefore swallows its own errors.
    add_column($pdo, 'posts', 'image', "VARCHAR(255) NULL AFTER content");
    add_column($pdo, 'users', 'avatar', "VARCHAR(255) NULL AFTER avatar_color");

    // Migration: add posts.company_id so a post can be authored by a company page.
    add_column($pdo, 'posts', 'company_id', "INT NULL AFTER user_id");
    // Default posts, which are there before an exercise starts (see world.php)
    add_column($pdo, 'posts', 'starter', "TINYINT NOT NULL DEFAULT 0");

    /* Migrations for exercise seeding.
     *
     * Engagement in this app is relational: followers are rows in `edges` /
     * `company_followers`, likes are rows in `likes`. An exercise seed pack
     * supplies flat numbers ("10,850 followers") that cannot be represented
     * that way without inventing tens of thousands of accounts, so those
     * figures are stored as a *baseline* that is added to the real, live count.
     * Anything participants do during the exercise still moves the number. */
    $addCols = [
        'users' => [
            'email'              => "VARCHAR(191) NULL",
            'website'            => "VARCHAR(255) NOT NULL DEFAULT ''",
            'verified'           => "TINYINT NOT NULL DEFAULT 0",
            'baseline_followers' => "INT NOT NULL DEFAULT 0",
        ],
        'companies' => [
            'verified'           => "TINYINT NOT NULL DEFAULT 0",
            'baseline_followers' => "INT NOT NULL DEFAULT 0",
        ],
        'posts' => [
            'baseline_likes'    => "INT NOT NULL DEFAULT 0",
            'baseline_comments' => "INT NOT NULL DEFAULT 0",
            'baseline_shares'   => "INT NOT NULL DEFAULT 0",
        ],
    ];
    foreach ($addCols as $table => $cols) {
        foreach ($cols as $col => $def) {
            add_column($pdo, $table, $col, $def);
        }
    }

    $done = true;
}

/* ------------------------------------------------------------------ *
 * Settings
 * ------------------------------------------------------------------ */

function get_setting(PDO $pdo, string $key, ?string $default = null): ?string
{
    $stmt = $pdo->prepare("SELECT `value` FROM settings WHERE `key` = ?");
    $stmt->execute([$key]);
    $row = $stmt->fetch();
    return $row ? $row['value'] : $default;
}

function set_setting(PDO $pdo, string $key, string $value): void
{
    $stmt = $pdo->prepare(
        "INSERT INTO settings(`key`, `value`) VALUES(?, ?)
         ON DUPLICATE KEY UPDATE `value` = VALUES(`value`)"
    );
    $stmt->execute([$key, $value]);
}

/* ------------------------------------------------------------------ *
 * Auth helpers
 * ------------------------------------------------------------------ */

function hash_password(string $password): string
{
    return password_hash($password, PASSWORD_DEFAULT);
}

function verify_password(string $password, string $hash): bool
{
    return password_verify($password, $hash);
}

function current_user(PDO $pdo): ?array
{
    if (empty($_COOKIE[COOKIE_NAME])) {
        return null;
    }
    $token = (string) $_COOKIE[COOKIE_NAME];
    $stmt = $pdo->prepare(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?"
    );
    $stmt->execute([$token]);
    $row = $stmt->fetch();
    return $row ?: null;
}

function start_session_for(PDO $pdo, int $userId): array
{
    $token = bin2hex(random_bytes(32));
    $stmt = $pdo->prepare(
        "INSERT INTO sessions(token, user_id, created_at) VALUES(?, ?, ?)"
    );
    $stmt->execute([$token, $userId, time()]);

    // 7-day cookie, HttpOnly, SameSite=Lax. Per-platform name avoids clobbering
    // sessions when multiple platforms share one hostname.
    setcookie(COOKIE_NAME, $token, [
        'expires'  => time() + 604800,
        'path'     => '/',
        'httponly' => true,
        'samesite' => 'Lax',
    ]);

    $stmt = $pdo->prepare("SELECT * FROM users WHERE id = ?");
    $stmt->execute([$userId]);
    $user = $stmt->fetch();
    return user_public($pdo, $user, $userId);
}

function end_session(PDO $pdo): void
{
    if (!empty($_COOKIE[COOKIE_NAME])) {
        $stmt = $pdo->prepare("DELETE FROM sessions WHERE token = ?");
        $stmt->execute([(string) $_COOKIE[COOKIE_NAME]]);
    }
    setcookie(COOKIE_NAME, '', [
        'expires' => time() - 3600,
        'path'    => '/',
    ]);
}

/* ------------------------------------------------------------------ *
 * Serialization  (shapes must match the frontend exactly)
 * ------------------------------------------------------------------ */

function user_public(PDO $pdo, array $user, ?int $viewerId = null): array
{
    $uid = (int) $user['id'];

    $stmt = $pdo->prepare("SELECT COUNT(*) c FROM edges WHERE followee_id = ?");
    $stmt->execute([$uid]);
    $followers = (int) $stmt->fetch()['c'];

    $stmt = $pdo->prepare("SELECT COUNT(*) c FROM edges WHERE follower_id = ?");
    $stmt->execute([$uid]);
    $following = (int) $stmt->fetch()['c'];

    $stmt = $pdo->prepare(
        "SELECT COUNT(*) c FROM posts WHERE user_id = ? AND reply_to IS NULL"
    );
    $stmt->execute([$uid]);
    $postCount = (int) $stmt->fetch()['c'];

    $isLinked = false;
    if ($viewerId && $viewerId !== $uid) {
        $stmt = $pdo->prepare(
            "SELECT 1 FROM edges WHERE follower_id = ? AND followee_id = ?"
        );
        $stmt->execute([$viewerId, $uid]);
        $isLinked = (bool) $stmt->fetch();
    }

    return [
        'id'           => $uid,
        'username'     => $user['username'],
        'display_name' => $user['display_name'],
        'bio'          => $user['bio'] ?? '',
        'headline'     => $user['headline'] ?? '',
        'location'     => $user['location'] ?? '',
        'company'      => $user['company'] ?? '',
        'avatar_color' => $user['avatar_color'],
        'avatar'       => $user['avatar'] ?? null,
        'is_admin'     => (bool) $user['is_admin'],
        'verified'     => (bool) ($user['verified'] ?? 0),
        'website'      => $user['website'] ?? '',
        'followers'    => $followers + (int) ($user['baseline_followers'] ?? 0),
        'following'    => $following,
        'post_count'   => $postCount,
        'is_linked'    => $isLinked,
    ];
}

function post_public(PDO $pdo, array $post, ?int $viewerId = null): array
{
    $pid = (int) $post['id'];

    $stmt = $pdo->prepare("SELECT * FROM users WHERE id = ?");
    $stmt->execute([(int) $post['user_id']]);
    $author = $stmt->fetch();

    $stmt = $pdo->prepare("SELECT COUNT(*) c FROM likes WHERE post_id = ?");
    $stmt->execute([$pid]);
    $likes = (int) $stmt->fetch()['c'];

    $stmt = $pdo->prepare("SELECT COUNT(*) c FROM posts WHERE reply_to = ?");
    $stmt->execute([$pid]);
    $replies = (int) $stmt->fetch()['c'];

    // Seeded baselines (see ensure_schema) sit underneath the live counts.
    $likes   += (int) ($post['baseline_likes'] ?? 0);
    $replies += (int) ($post['baseline_comments'] ?? 0);

    $liked = false;
    if ($viewerId) {
        $stmt = $pdo->prepare(
            "SELECT 1 FROM likes WHERE post_id = ? AND user_id = ?"
        );
        $stmt->execute([$pid, $viewerId]);
        $liked = (bool) $stmt->fetch();
    }

    $authorObj = [
        'id'           => (int) $author['id'],
        'username'     => $author['username'],
        'display_name' => $author['display_name'],
        'headline'     => $author['headline'] ?? '',
        'avatar_color' => $author['avatar_color'],
        'avatar'       => $author['avatar'] ?? null,
        'verified'     => (bool) ($author['verified'] ?? 0),
        'is_company'   => false,
    ];
    $companyRef = null;
    if (!empty($post['company_id'])) {
        $cs = $pdo->prepare("SELECT * FROM companies WHERE id = ?");
        $cs->execute([(int) $post['company_id']]);
        $co = $cs->fetch();
        if ($co) {
            $authorObj = [
                'id'           => (int) $co['id'],
                'username'     => null,
                'slug'         => $co['slug'],
                'display_name' => $co['name'],
                'headline'     => $co['industry'] ?? '',
                'avatar_color' => '#0a66c2',
                'avatar'       => $co['logo'] ?? null,
                'verified'     => (bool) ($co['verified'] ?? 0),
                'is_company'   => true,
            ];
            $companyRef = ['id' => (int) $co['id'], 'slug' => $co['slug'], 'name' => $co['name']];
        }
    }

    return [
        'id'         => $pid,
        'content'    => $post['content'],
        'image'      => $post['image'] ?? null,
        'reply_to'   => $post['reply_to'] !== null ? (int) $post['reply_to'] : null,
        'created_at' => (int) $post['created_at'],
        'shares'     => (int) ($post['baseline_shares'] ?? 0),
        'likes'      => $likes,
        'replies'    => $replies,
        'liked'      => $liked,
        'company'    => $companyRef,
        'author'     => $authorObj,
    ];
}

function company_public(PDO $pdo, array $c, ?int $viewerId = null): array
{
    $cid = (int) $c['id'];

    $stmt = $pdo->prepare("SELECT COUNT(*) n FROM company_followers WHERE company_id = ?");
    $stmt->execute([$cid]);
    $followers = (int) $stmt->fetch()['n'] + (int) ($c['baseline_followers'] ?? 0);

    $stmt = $pdo->prepare("SELECT COUNT(*) n FROM posts WHERE company_id = ? AND reply_to IS NULL");
    $stmt->execute([$cid]);
    $postCount = (int) $stmt->fetch()['n'];

    $isFollowing = false;
    if ($viewerId) {
        $stmt = $pdo->prepare("SELECT 1 FROM company_followers WHERE company_id = ? AND user_id = ?");
        $stmt->execute([$cid, $viewerId]);
        $isFollowing = (bool) $stmt->fetch();
    }

    return [
        'id'           => $cid,
        'slug'         => $c['slug'],
        'name'         => $c['name'],
        'industry'     => $c['industry'] ?? '',
        'tagline'      => $c['tagline'] ?? '',
        'about'        => $c['about'] ?? '',
        'logo'         => $c['logo'] ?? null,
        'verified'     => (bool) ($c['verified'] ?? 0),
        'location'     => $c['location'] ?? '',
        'website'      => $c['website'] ?? '',
        'owner_id'     => $c['owner_id'] !== null ? (int) $c['owner_id'] : null,
        'is_owner'     => $viewerId !== null && (int) $c['owner_id'] === $viewerId,
        'is_following' => $isFollowing,
        'followers'    => $followers,
        'post_count'   => $postCount,
        'created_at'   => (int) $c['created_at'],
    ];
}

/* ------------------------------------------------------------------ *
 * HTTP helpers
 * ------------------------------------------------------------------ */

function send_json($data, int $status = 200): void
{
    http_response_code($status);
    header('Content-Type: application/json');
    echo json_encode($data);
    exit;
}

function send_error(string $message, int $status = 400): void
{
    send_json(['error' => $message], $status);
}

function read_json_body(): array
{
    $raw = file_get_contents('php://input');
    if ($raw === false || $raw === '') {
        return [];
    }
    $data = json_decode($raw, true);
    return is_array($data) ? $data : [];
}

function slugify(string $s): string
{
    $s = strtolower(trim($s));
    $s = preg_replace('/[^a-z0-9]+/', '-', $s);
    $s = trim((string) $s, '-');
    return $s === '' ? 'page' : substr($s, 0, 160);
}

function company_unique_slug(PDO $pdo, string $base): string
{
    $slug = $base;
    $i = 2;
    while (true) {
        $stmt = $pdo->prepare("SELECT id FROM companies WHERE slug = ?");
        $stmt->execute([$slug]);
        if (!$stmt->fetch()) {
            return $slug;
        }
        $slug = $base . '-' . $i;
        $i++;
    }
}

/* ------------------------------------------------------------------ *
 * Uploads
 * ------------------------------------------------------------------ */

const UPLOAD_MAX_BYTES = 5 * 1024 * 1024;         // 5 MB
const UPLOAD_TYPES = [                              // mime => extension
    'image/jpeg' => 'jpg',
    'image/png'  => 'png',
    'image/gif'  => 'gif',
    'image/webp' => 'webp',
];

function upload_dir(): string
{
    return __DIR__ . '/uploads';
}

/**
 * Validate a client-supplied image reference (as returned by /api/upload)
 * before storing it on a post. Guards against path traversal / arbitrary paths.
 * Returns the clean "uploads/<name>" string, or null if not acceptable.
 */
function clean_image_ref(?string $ref): ?string
{
    if ($ref === null || $ref === '') {
        return null;
    }
    if (!preg_match('#^uploads/[A-Za-z0-9._-]+$#', $ref)) {
        return null;
    }
    if (strpos($ref, '..') !== false) {
        return null;
    }
    if (!is_file(__DIR__ . '/' . $ref)) {
        return null;
    }
    return $ref;
}
