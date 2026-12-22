<?php
/**
 * API front controller for "things". Handles every /api/* request.
 * Public routes need no authentication; /api/admin/* (except login) require
 * an admin session.
 */

declare(strict_types=1);

require_once __DIR__ . '/lib.php';

try {
    $pdo = db();
    maybe_autoseed($pdo);
    route($pdo);
} catch (PDOException $e) {
    send_error('database error: ' . $e->getMessage(), 500);
} catch (Throwable $e) {
    send_error('server error: ' . $e->getMessage(), 500);
}

function maybe_autoseed(PDO $pdo): void
{
    $count = (int) $pdo->query("SELECT COUNT(*) c FROM admins")->fetch()['c'];
    if ($count === 0 && file_exists(__DIR__ . '/seed.php')) {
        require __DIR__ . '/seed.php';
        try {
            seed_run($pdo);
        } catch (PDOException $e) {
            // Another concurrent first-request may have seeded already; ignore.
        }
    }
}

function path_parts(): array
{
    $uri  = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?? '/';
    $rest = preg_replace('#^.*?/api#', '', $uri, 1) ?? '';
    $parts = array_values(array_filter(explode('/', $rest), fn($p) => $p !== ''));
    return array_map('rawurldecode', $parts);
}

function route(PDO $pdo): void
{
    $method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
    $parts  = path_parts();
    $admin  = current_admin($pdo);

    /* ================= PUBLIC ================= */

    if ($parts === ['config'] && $method === 'GET') {
        send_json([
            'name'       => SITE_NAME,
            'tagline'    => SITE_TAGLINE,
            'categories' => CATEGORIES,
            'admin'      => $admin ? ['username' => $admin['username']] : null,
        ]);
    }

    if ($parts === ['home'] && $method === 'GET') {
        api_home($pdo);
    }

    if ($parts === ['articles'] && $method === 'GET') {
        api_articles($pdo);
    }

    if (count($parts) === 2 && $parts[0] === 'article' && $method === 'GET') {
        api_article($pdo, $parts[1]);
    }

    if ($parts === ['quizzes'] && $method === 'GET') {
        $rows = $pdo->query(
            "SELECT * FROM quizzes WHERE published = 1 ORDER BY created_at DESC"
        )->fetchAll();
        send_json(array_map(fn($q) => quiz_public($pdo, $q), $rows));
    }

    if (count($parts) === 2 && $parts[0] === 'quiz' && $method === 'GET') {
        $stmt = $pdo->prepare("SELECT * FROM quizzes WHERE id = ?");
        $stmt->execute([(int) $parts[1]]);
        $q = $stmt->fetch();
        if (!$q || (!$q['published'] && !$admin)) {
            send_error('quiz not found', 404);
        }
        send_json(quiz_public($pdo, $q, true));
    }

    /* ================= ADMIN AUTH ================= */

    if ($parts === ['admin', 'login'] && $method === 'POST') {
        $data = read_json_body();
        $username = strtolower(trim((string) ($data['username'] ?? '')));
        $stmt = $pdo->prepare("SELECT * FROM admins WHERE username = ?");
        $stmt->execute([$username]);
        $a = $stmt->fetch();
        if (!$a || !verify_password((string) ($data['password'] ?? ''), $a['pw_hash'])) {
            send_error('invalid username or password', 401);
        }
        start_admin_session($pdo, (int) $a['id']);
        send_json(['username' => $a['username']]);
    }

    if ($parts === ['admin', 'logout'] && $method === 'POST') {
        end_admin_session($pdo);
        send_json(['ok' => true]);
    }

    if ($parts === ['admin', 'me'] && $method === 'GET') {
        send_json($admin ? ['username' => $admin['username']] : null);
    }

    /* ================= ADMIN-ONLY ================= */

    $adminOnly = (count($parts) >= 1 && $parts[0] === 'admin') || $parts === ['upload'];
    if ($adminOnly && !$admin) {
        send_error('admin authentication required', 401);
    }

    if ($parts === ['upload'] && $method === 'POST') {
        api_upload();
    }

    if ($parts === ['admin', 'articles'] && $method === 'GET') {
        $rows = $pdo->query("SELECT * FROM articles ORDER BY created_at DESC")->fetchAll();
        send_json(array_map(fn($a) => article_public($a), $rows));
    }

    if ($parts === ['admin', 'article'] && $method === 'POST') {
        api_save_article($pdo, null);
    }

    if (count($parts) === 3 && $parts[0] === 'admin' && $parts[1] === 'article' && $method === 'POST'
        && ctype_digit((string) $parts[2])) {
        api_save_article($pdo, (int) $parts[2]);
    }

    if (count($parts) === 4 && $parts[0] === 'admin' && $parts[1] === 'article'
        && $parts[3] === 'delete' && $method === 'POST') {
        $stmt = $pdo->prepare("DELETE FROM articles WHERE id = ?");
        $stmt->execute([(int) $parts[2]]);
        send_json(['ok' => true]);
    }

    if ($parts === ['admin', 'quizzes'] && $method === 'GET') {
        $rows = $pdo->query("SELECT * FROM quizzes ORDER BY created_at DESC")->fetchAll();
        send_json(array_map(fn($q) => quiz_public($pdo, $q), $rows));
    }

    if ($parts === ['admin', 'quiz'] && $method === 'POST') {
        api_save_quiz($pdo, null);
    }

    if (count($parts) === 3 && $parts[0] === 'admin' && $parts[1] === 'quiz' && $method === 'POST'
        && ctype_digit((string) $parts[2])) {
        api_save_quiz($pdo, (int) $parts[2]);
    }

    if (count($parts) === 4 && $parts[0] === 'admin' && $parts[1] === 'quiz'
        && $parts[3] === 'delete' && $method === 'POST') {
        $stmt = $pdo->prepare("DELETE FROM quizzes WHERE id = ?");
        $stmt->execute([(int) $parts[2]]);
        send_json(['ok' => true]);
    }

    send_error('unknown endpoint: /' . implode('/', $parts), 404);
}

/* ------------------------------------------------------------------ *
 * Public handlers
 * ------------------------------------------------------------------ */

function api_home(PDO $pdo): void
{
    $latest = $pdo->query(
        "SELECT * FROM articles WHERE published = 1 ORDER BY created_at DESC LIMIT 13"
    )->fetchAll();

    $lead = $latest ? article_public($latest[0], true) : null;
    $top  = [];
    foreach (array_slice($latest, 1) as $a) {
        $top[] = article_public($a);
    }

    $byCategory = [];
    foreach (CATEGORIES as $cat) {
        $stmt = $pdo->prepare(
            "SELECT * FROM articles WHERE published = 1 AND category = ?
             ORDER BY created_at DESC LIMIT 4"
        );
        $stmt->execute([$cat]);
        $items = array_map(fn($a) => article_public($a), $stmt->fetchAll());
        if ($items) {
            $byCategory[] = ['category' => $cat, 'articles' => $items];
        }
    }

    $quizRow = $pdo->query(
        "SELECT * FROM quizzes WHERE published = 1 ORDER BY created_at DESC LIMIT 1"
    )->fetch();

    send_json([
        'lead'        => $lead,
        'top'         => $top,
        'by_category' => $byCategory,
        'latest_quiz' => $quizRow ? quiz_public($pdo, $quizRow) : null,
    ]);
}

function api_articles(PDO $pdo): void
{
    $category = $_GET['category'] ?? null;
    $q        = trim((string) ($_GET['q'] ?? ''));
    $limit    = max(1, min(60, (int) ($_GET['limit'] ?? 40)));

    $where = ['published = 1'];
    $args  = [];
    if ($category !== null && $category !== '') {
        $where[] = 'category = ?';
        $args[] = $category;
    }
    if ($q !== '') {
        $where[] = '(title LIKE ? OR summary LIKE ?)';
        $args[] = '%' . $q . '%';
        $args[] = '%' . $q . '%';
    }
    $sql = "SELECT * FROM articles WHERE " . implode(' AND ', $where)
         . " ORDER BY created_at DESC LIMIT " . $limit;
    $stmt = $pdo->prepare($sql);
    $stmt->execute($args);
    send_json(array_map(fn($a) => article_public($a), $stmt->fetchAll()));
}

function api_article(PDO $pdo, string $slug): void
{
    $admin = current_admin($pdo);
    $stmt = $pdo->prepare("SELECT * FROM articles WHERE slug = ?");
    $stmt->execute([$slug]);
    $a = $stmt->fetch();
    if (!$a || (!$a['published'] && !$admin)) {
        send_error('article not found', 404);
    }
    // A few related stories from the same category.
    $stmt = $pdo->prepare(
        "SELECT * FROM articles WHERE published = 1 AND category = ? AND id <> ?
         ORDER BY created_at DESC LIMIT 4"
    );
    $stmt->execute([$a['category'], (int) $a['id']]);
    send_json([
        'article' => article_public($a, true),
        'related' => array_map(fn($r) => article_public($r), $stmt->fetchAll()),
    ]);
}

/* ------------------------------------------------------------------ *
 * Admin handlers
 * ------------------------------------------------------------------ */

function api_save_article(PDO $pdo, ?int $id): void
{
    $d = read_json_body();
    $title = trim((string) ($d['title'] ?? ''));
    $category = (string) ($d['category'] ?? '');
    if ($title === '') {
        send_error('a headline is required');
    }
    if (!in_array($category, CATEGORIES, true)) {
        $category = CATEGORIES[0];
    }
    $summary   = trim((string) ($d['summary'] ?? ''));
    $body      = trim((string) ($d['body'] ?? ''));
    $byline    = trim((string) ($d['byline'] ?? '')) ?: 'Things reporter';
    $image     = clean_image_ref($d['image'] ?? null);
    $published = array_key_exists('published', $d) ? (int) (bool) $d['published'] : 1;
    $now = time();

    if ($id === null) {
        $slug = unique_slug($pdo, slugify($title));
        $stmt = $pdo->prepare(
            "INSERT INTO articles(slug, title, category, summary, body, image, byline,
                                  published, created_at, updated_at)
             VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        );
        $stmt->execute([$slug, $title, $category, $summary, $body, $image, $byline,
                        $published, $now, $now]);
        $id = (int) $pdo->lastInsertId();
    } else {
        $stmt = $pdo->prepare("SELECT * FROM articles WHERE id = ?");
        $stmt->execute([$id]);
        $existing = $stmt->fetch();
        if (!$existing) {
            send_error('article not found', 404);
        }
        $slug = unique_slug($pdo, slugify($title), $id);
        $stmt = $pdo->prepare(
            "UPDATE articles SET slug=?, title=?, category=?, summary=?, body=?, image=?,
                    byline=?, published=?, updated_at=? WHERE id=?"
        );
        $stmt->execute([$slug, $title, $category, $summary, $body, $image, $byline,
                        $published, $now, $id]);
    }
    $stmt = $pdo->prepare("SELECT * FROM articles WHERE id = ?");
    $stmt->execute([$id]);
    send_json(article_public($stmt->fetch(), true));
}

function api_save_quiz(PDO $pdo, ?int $id): void
{
    $d = read_json_body();
    $title = trim((string) ($d['title'] ?? '')) ?: 'Things Quiz';
    $published = array_key_exists('published', $d) ? (int) (bool) $d['published'] : 1;
    $questions = is_array($d['questions'] ?? null) ? $d['questions'] : [];
    $now = time();

    if ($id === null) {
        $stmt = $pdo->prepare("INSERT INTO quizzes(title, published, created_at) VALUES(?, ?, ?)");
        $stmt->execute([$title, $published, $now]);
        $id = (int) $pdo->lastInsertId();
    } else {
        $stmt = $pdo->prepare("UPDATE quizzes SET title=?, published=? WHERE id=?");
        $stmt->execute([$title, $published, $id]);
        $stmt = $pdo->prepare("DELETE FROM quiz_questions WHERE quiz_id = ?");
        $stmt->execute([$id]);
    }

    $ins = $pdo->prepare(
        "INSERT INTO quiz_questions(quiz_id, position, question, options, correct, explanation)
         VALUES(?, ?, ?, ?, ?, ?)"
    );
    $pos = 0;
    foreach ($questions as $q) {
        $qt = trim((string) ($q['question'] ?? ''));
        $opts = is_array($q['options'] ?? null) ? array_values($q['options']) : [];
        $opts = array_slice(array_map(fn($o) => (string) $o, $opts), 0, 6);
        if ($qt === '' || count($opts) < 2) {
            continue;
        }
        $correct = (int) ($q['correct'] ?? 0);
        if ($correct < 0 || $correct >= count($opts)) {
            $correct = 0;
        }
        $ins->execute([
            $id, $pos, $qt, json_encode($opts), $correct,
            trim((string) ($q['explanation'] ?? '')),
        ]);
        $pos++;
    }

    $stmt = $pdo->prepare("SELECT * FROM quizzes WHERE id = ?");
    $stmt->execute([$id]);
    send_json(quiz_public($pdo, $stmt->fetch(), true));
}

function api_upload(): void
{
    if (empty($_FILES['file']) || !is_array($_FILES['file'])) {
        send_error('no file received (it may have exceeded the server upload limit)');
    }
    $f = $_FILES['file'];
    if (($f['error'] ?? UPLOAD_ERR_NO_FILE) !== UPLOAD_ERR_OK) {
        send_error('upload failed (php error code ' . (int) ($f['error'] ?? -1) . ')');
    }
    if (($f['size'] ?? 0) <= 0 || $f['size'] > UPLOAD_MAX_BYTES) {
        send_error('image must be between 1 byte and ' . (int) (UPLOAD_MAX_BYTES / 1048576) . ' MB');
    }
    $finfo = new finfo(FILEINFO_MIME_TYPE);
    $mime = $finfo->file($f['tmp_name']);
    if (!isset(UPLOAD_TYPES[$mime])) {
        send_error('unsupported file type (allowed: JPEG, PNG, GIF, WebP)');
    }
    $dir = upload_dir();
    if (!is_dir($dir) && !@mkdir($dir, 0775, true) && !is_dir($dir)) {
        send_error('server cannot create the uploads directory', 500);
    }
    $name = bin2hex(random_bytes(16)) . '.' . UPLOAD_TYPES[$mime];
    if (!move_uploaded_file($f['tmp_name'], $dir . '/' . $name)) {
        send_error('could not store the uploaded file', 500);
    }
    @chmod($dir . '/' . $name, 0644);
    send_json(['url' => 'uploads/' . $name]);
}
