<?php
/**
 * Shared library for the "things" news site (PHP + MySQL/MariaDB).
 * No frameworks, no Composer — just PHP with PDO.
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
    $dsn = sprintf('mysql:host=%s;port=%d;dbname=%s;charset=utf8mb4', DB_HOST, DB_PORT, DB_NAME);
    $pdo = new PDO($dsn, DB_USER, DB_PASS, [
        PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES   => false,
    ]);
    ensure_schema($pdo);
    return $pdo;
}

function db_server(): PDO
{
    $dsn = sprintf('mysql:host=%s;port=%d;charset=utf8mb4', DB_HOST, DB_PORT);
    return new PDO($dsn, DB_USER, DB_PASS, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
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
        "CREATE TABLE IF NOT EXISTS admins (
            id         INT AUTO_INCREMENT PRIMARY KEY,
            username   VARCHAR(191) NOT NULL UNIQUE,
            pw_hash    VARCHAR(255) NOT NULL,
            created_at BIGINT NOT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS sessions (
            token      VARCHAR(191) NOT NULL PRIMARY KEY,
            admin_id   INT NOT NULL,
            created_at BIGINT NOT NULL,
            CONSTRAINT fk_sessions_admin FOREIGN KEY (admin_id)
                REFERENCES admins(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS articles (
            id         INT AUTO_INCREMENT PRIMARY KEY,
            slug       VARCHAR(200) NOT NULL UNIQUE,
            title      VARCHAR(300) NOT NULL,
            category   VARCHAR(50)  NOT NULL,
            summary    TEXT,
            body       MEDIUMTEXT,
            image      VARCHAR(255) NULL,
            byline     VARCHAR(120) NOT NULL DEFAULT 'Things reporter',
            published  TINYINT NOT NULL DEFAULT 1,
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            KEY idx_articles_cat (category),
            KEY idx_articles_pub (published, created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS quizzes (
            id         INT AUTO_INCREMENT PRIMARY KEY,
            title      VARCHAR(200) NOT NULL,
            published  TINYINT NOT NULL DEFAULT 1,
            created_at BIGINT NOT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    $pdo->exec(
        "CREATE TABLE IF NOT EXISTS quiz_questions (
            id          INT AUTO_INCREMENT PRIMARY KEY,
            quiz_id     INT NOT NULL,
            position    INT NOT NULL DEFAULT 0,
            question    TEXT NOT NULL,
            options     TEXT NOT NULL,
            correct     TINYINT NOT NULL DEFAULT 0,
            explanation TEXT NULL,
            CONSTRAINT fk_qq_quiz FOREIGN KEY (quiz_id)
                REFERENCES quizzes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    );
    // Default stories, which are there before an exercise starts (see seed.php)
    if (!$pdo->query("SHOW COLUMNS FROM articles LIKE 'starter'")->fetch()) {
        $pdo->exec("ALTER TABLE articles ADD COLUMN starter TINYINT NOT NULL DEFAULT 0");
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
 * Admin auth
 * ------------------------------------------------------------------ */

function hash_password(string $p): string { return password_hash($p, PASSWORD_DEFAULT); }
function verify_password(string $p, string $h): bool { return password_verify($p, $h); }

function current_admin(PDO $pdo): ?array
{
    if (empty($_COOKIE[COOKIE_NAME])) {
        return null;
    }
    $stmt = $pdo->prepare(
        "SELECT a.* FROM sessions s JOIN admins a ON a.id = s.admin_id WHERE s.token = ?"
    );
    $stmt->execute([(string) $_COOKIE[COOKIE_NAME]]);
    return $stmt->fetch() ?: null;
}

function start_admin_session(PDO $pdo, int $adminId): void
{
    $token = bin2hex(random_bytes(32));
    $stmt = $pdo->prepare("INSERT INTO sessions(token, admin_id, created_at) VALUES(?, ?, ?)");
    $stmt->execute([$token, $adminId, time()]);
    setcookie(COOKIE_NAME, $token, [
        'expires' => time() + 604800, 'path' => '/', 'httponly' => true, 'samesite' => 'Lax',
    ]);
}

function end_admin_session(PDO $pdo): void
{
    if (!empty($_COOKIE[COOKIE_NAME])) {
        $stmt = $pdo->prepare("DELETE FROM sessions WHERE token = ?");
        $stmt->execute([(string) $_COOKIE[COOKIE_NAME]]);
    }
    setcookie(COOKIE_NAME, '', ['expires' => time() - 3600, 'path' => '/']);
}

/* ------------------------------------------------------------------ *
 * Serialization
 * ------------------------------------------------------------------ */

function article_public(array $a, bool $withBody = false): array
{
    $out = [
        'id'         => (int) $a['id'],
        'slug'       => $a['slug'],
        'title'      => $a['title'],
        'category'   => $a['category'],
        'summary'    => $a['summary'] ?? '',
        'image'      => $a['image'] ?? null,
        'byline'     => $a['byline'] ?? 'Things reporter',
        'published'  => (bool) $a['published'],
        'created_at' => (int) $a['created_at'],
        'updated_at' => (int) $a['updated_at'],
    ];
    if ($withBody) {
        $out['body'] = $a['body'] ?? '';
    }
    return $out;
}

function quiz_public(PDO $pdo, array $q, bool $withQuestions = false): array
{
    $qid = (int) $q['id'];
    $stmt = $pdo->prepare("SELECT COUNT(*) c FROM quiz_questions WHERE quiz_id = ?");
    $stmt->execute([$qid]);
    $out = [
        'id'             => $qid,
        'title'          => $q['title'],
        'published'      => (bool) $q['published'],
        'created_at'     => (int) $q['created_at'],
        'question_count' => (int) $stmt->fetch()['c'],
    ];
    if ($withQuestions) {
        $stmt = $pdo->prepare(
            "SELECT * FROM quiz_questions WHERE quiz_id = ? ORDER BY position ASC, id ASC"
        );
        $stmt->execute([$qid]);
        $out['questions'] = [];
        foreach ($stmt->fetchAll() as $row) {
            $opts = json_decode($row['options'], true);
            $out['questions'][] = [
                'id'          => (int) $row['id'],
                'position'    => (int) $row['position'],
                'question'    => $row['question'],
                'options'     => is_array($opts) ? $opts : [],
                'correct'     => (int) $row['correct'],
                'explanation' => $row['explanation'] ?? '',
            ];
        }
    }
    return $out;
}

/* ------------------------------------------------------------------ *
 * Helpers
 * ------------------------------------------------------------------ */

function slugify(string $title): string
{
    $s = strtolower(trim($title));
    $s = preg_replace('/[^a-z0-9]+/', '-', $s);
    $s = trim((string) $s, '-');
    if ($s === '') {
        $s = 'article';
    }
    return substr($s, 0, 160);
}

function unique_slug(PDO $pdo, string $base, ?int $ignoreId = null): string
{
    $slug = $base;
    $i = 2;
    while (true) {
        if ($ignoreId !== null) {
            $stmt = $pdo->prepare("SELECT id FROM articles WHERE slug = ? AND id <> ?");
            $stmt->execute([$slug, $ignoreId]);
        } else {
            $stmt = $pdo->prepare("SELECT id FROM articles WHERE slug = ?");
            $stmt->execute([$slug]);
        }
        if (!$stmt->fetch()) {
            return $slug;
        }
        $slug = $base . '-' . $i;
        $i++;
    }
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

/* ------------------------------------------------------------------ *
 * Uploads
 * ------------------------------------------------------------------ */

const UPLOAD_MAX_BYTES = 6 * 1024 * 1024;          // 6 MB
const UPLOAD_TYPES = [
    'image/jpeg' => 'jpg',
    'image/png'  => 'png',
    'image/gif'  => 'gif',
    'image/webp' => 'webp',
];

function upload_dir(): string { return __DIR__ . '/uploads'; }

function clean_image_ref(?string $ref): ?string
{
    if ($ref === null || $ref === '') {
        return null;
    }
    if (!preg_match('#^uploads/[A-Za-z0-9._-]+$#', $ref) || strpos($ref, '..') !== false) {
        return null;
    }
    if (!is_file(__DIR__ . '/' . $ref)) {
        return null;
    }
    return $ref;
}
