<?php
/**
 * API front controller.  Handles every /api/* request for this platform.
 * The route table mirrors the original reference implementation exactly, so
 * the shared frontend (common.js + the platform HTML) works unchanged.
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

/**
 * On a fresh database (no users yet) load this platform's demo data
 * automatically, mirroring the "seed on first run" behaviour of the original.
 */
function maybe_autoseed(PDO $pdo): void
{
    $count = (int) $pdo->query("SELECT COUNT(*) c FROM users")->fetch()['c'];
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
    // Strip everything up to and including the first "/api" segment.
    $rest = preg_replace('#^.*?/api#', '', $uri, 1);
    $rest = $rest ?? '';
    $parts = array_values(array_filter(explode('/', $rest), fn($p) => $p !== ''));
    return array_map('rawurldecode', $parts);
}

function route(PDO $pdo): void
{
    $method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
    $parts  = path_parts();
    $me     = current_user($pdo);

    /* ---- config ------------------------------------------------------ */
    if ($parts === ['config'] && $method === 'GET') {
        $platform = $_GET['platform'] ?? null;
        if ($platform !== PLATFORM_KEY) {
            send_error('unknown platform');
        }
        $reg = get_setting($pdo, 'registration_open', '1') === '1';
        send_json([
            'name'              => PLATFORM_NAME,
            'edge'              => PLATFORM_EDGE,
            'max_len'           => PLATFORM_MAX_LEN,
            'platform'          => PLATFORM_KEY,
            'registration_open' => $reg,
            'me'                => $me ? user_public($pdo, $me, (int) $me['id']) : null,
        ]);
    }

    /* ---- auth -------------------------------------------------------- */
    if ($parts === ['register'] && $method === 'POST') {
        api_register($pdo);
    }
    if ($parts === ['login'] && $method === 'POST') {
        api_login($pdo);
    }
    if ($parts === ['logout'] && $method === 'POST') {
        end_session($pdo);
        send_json(['ok' => true]);
    }

    /* Everything below requires a session. */
    if (!$me) {
        send_error('not authenticated', 401);
    }
    $meId = (int) $me['id'];

    /* ---- feed -------------------------------------------------------- */
    if ($parts === ['feed'] && $method === 'GET') {
        $scope = $_GET['scope'] ?? 'all';
        if ($scope === 'companies') {
            $stmt = $pdo->query(
                "SELECT * FROM posts WHERE reply_to IS NULL AND company_id IS NOT NULL
                 ORDER BY created_at DESC LIMIT 100"
            );
        } elseif ($scope === 'following') {
            $stmt = $pdo->prepare(
                "SELECT p.* FROM posts p
                 WHERE p.reply_to IS NULL
                   AND ( p.user_id = ?
                      OR p.user_id IN (SELECT followee_id FROM edges WHERE follower_id = ?)
                      OR p.company_id IN (SELECT company_id FROM company_followers WHERE user_id = ?) )
                 ORDER BY p.created_at DESC LIMIT 100"
            );
            $stmt->execute([$meId, $meId, $meId]);
        } else {
            $stmt = $pdo->query(
                "SELECT * FROM posts WHERE reply_to IS NULL
                 ORDER BY created_at DESC LIMIT 100"
            );
        }
        $out = [];
        foreach ($stmt->fetchAll() as $row) {
            $out[] = post_public($pdo, $row, $meId);
        }
        send_json($out);
    }

    /* ---- create post ------------------------------------------------- */
    if ($parts === ['post'] && $method === 'POST') {
        api_create_post($pdo, $me);
    }

    /* ---- image upload ------------------------------------------------ */
    if ($parts === ['upload'] && $method === 'POST') {
        api_upload($me);
    }

    /* ---- companies (LinkUp / 'connect' platform only) ---------------- */
    if (PLATFORM_EDGE === 'connect' && count($parts) >= 1
        && ($parts[0] === 'companies' || $parts[0] === 'company' || $parts[0] === 'company-suggestions')) {

        if ($parts === ['companies'] && $method === 'GET') {
            $rows = $pdo->query("SELECT * FROM companies ORDER BY name ASC")->fetchAll();
            send_json(array_map(fn($c) => company_public($pdo, $c, $meId), $rows));
        }
        if ($parts === ['company-suggestions'] && $method === 'GET') {
            $stmt = $pdo->prepare(
                "SELECT * FROM companies
                 WHERE id NOT IN (SELECT company_id FROM company_followers WHERE user_id = ?)
                 ORDER BY RAND() LIMIT 5"
            );
            $stmt->execute([$meId]);
            send_json(array_map(fn($c) => company_public($pdo, $c, $meId), $stmt->fetchAll()));
        }
        if ($parts === ['company'] && $method === 'POST') {
            api_save_company($pdo, $meId, null);
        }
        if (count($parts) === 2 && $parts[0] === 'company' && $method === 'GET') {
            $stmt = $pdo->prepare("SELECT * FROM companies WHERE slug = ? OR id = ?");
            $stmt->execute([$parts[1], ctype_digit((string) $parts[1]) ? (int) $parts[1] : 0]);
            $c = $stmt->fetch();
            if (!$c) {
                send_error('company not found', 404);
            }
            $ps = $pdo->prepare(
                "SELECT * FROM posts WHERE company_id = ? AND reply_to IS NULL
                 ORDER BY created_at DESC LIMIT 100"
            );
            $ps->execute([(int) $c['id']]);
            send_json([
                'company' => company_public($pdo, $c, $meId),
                'posts'   => array_map(fn($p) => post_public($pdo, $p, $meId), $ps->fetchAll()),
            ]);
        }
        if (count($parts) === 3 && $parts[0] === 'company' && $parts[2] === 'follow'
            && $method === 'POST' && ctype_digit((string) $parts[1])) {
            $cid = (int) $parts[1];
            $stmt = $pdo->prepare("SELECT 1 FROM company_followers WHERE company_id = ? AND user_id = ?");
            $stmt->execute([$cid, $meId]);
            if ($stmt->fetch()) {
                $pdo->prepare("DELETE FROM company_followers WHERE company_id = ? AND user_id = ?")
                    ->execute([$cid, $meId]);
                $following = false;
            } else {
                $pdo->prepare("INSERT IGNORE INTO company_followers(user_id, company_id, created_at) VALUES(?, ?, ?)")
                    ->execute([$meId, $cid, time()]);
                $following = true;
            }
            $n = $pdo->prepare("SELECT COUNT(*) n FROM company_followers WHERE company_id = ?");
            $n->execute([$cid]);
            send_json(['following' => $following, 'followers' => (int) $n->fetch()['n']]);
        }
        if (count($parts) === 3 && $parts[0] === 'company' && $parts[2] === 'post'
            && $method === 'POST' && ctype_digit((string) $parts[1])) {
            api_company_post($pdo, $meId, (int) $parts[1]);
        }
        if (count($parts) === 2 && $parts[0] === 'company' && $method === 'POST'
            && ctype_digit((string) $parts[1])) {
            api_save_company($pdo, $meId, (int) $parts[1]);
        }
    }

    /* ---- single post + replies -------------------------------------- */
    if (count($parts) === 2 && $parts[0] === 'post' && $method === 'GET') {
        $pid = (int) $parts[1];
        $stmt = $pdo->prepare("SELECT * FROM posts WHERE id = ?");
        $stmt->execute([$pid]);
        $post = $stmt->fetch();
        if (!$post) {
            send_error('not found', 404);
        }
        $stmt = $pdo->prepare(
            "SELECT * FROM posts WHERE reply_to = ? ORDER BY created_at ASC"
        );
        $stmt->execute([$pid]);
        $replies = [];
        foreach ($stmt->fetchAll() as $r) {
            $replies[] = post_public($pdo, $r, $meId);
        }
        send_json([
            'post'    => post_public($pdo, $post, $meId),
            'replies' => $replies,
        ]);
    }

    /* ---- like / unlike ---------------------------------------------- */
    if (count($parts) === 3 && $parts[0] === 'post' && $parts[2] === 'like' && $method === 'POST') {
        $pid = (int) $parts[1];
        $stmt = $pdo->prepare("SELECT 1 FROM likes WHERE post_id = ? AND user_id = ?");
        $stmt->execute([$pid, $meId]);
        if ($stmt->fetch()) {
            $stmt = $pdo->prepare("DELETE FROM likes WHERE post_id = ? AND user_id = ?");
            $stmt->execute([$pid, $meId]);
            $liked = false;
        } else {
            $stmt = $pdo->prepare(
                "INSERT INTO likes(user_id, post_id, created_at) VALUES(?, ?, ?)"
            );
            $stmt->execute([$meId, $pid, time()]);
            $liked = true;
        }
        $stmt = $pdo->prepare("SELECT COUNT(*) c FROM likes WHERE post_id = ?");
        $stmt->execute([$pid]);
        send_json(['liked' => $liked, 'likes' => (int) $stmt->fetch()['c']]);
    }

    /* ---- reply ------------------------------------------------------- */
    if (count($parts) === 3 && $parts[0] === 'post' && $parts[2] === 'reply' && $method === 'POST') {
        $pid  = (int) $parts[1];
        $data = read_json_body();
        $content = trim((string) ($data['content'] ?? ''));
        $image = clean_image_ref($data['image'] ?? null);
        if ($content === '' && $image === null) {
            send_error('empty reply');
        }
        $content = mb_substr($content, 0, PLATFORM_MAX_LEN);
        $stmt = $pdo->prepare(
            "INSERT INTO posts(user_id, content, image, reply_to, created_at) VALUES(?, ?, ?, ?, ?)"
        );
        $stmt->execute([$meId, $content, $image, $pid, time()]);
        send_json(['ok' => true]);
    }

    /* ---- user profile ------------------------------------------------ */
    if (count($parts) === 2 && $parts[0] === 'user' && $method === 'GET') {
        $stmt = $pdo->prepare("SELECT * FROM users WHERE username = ?");
        $stmt->execute([$parts[1]]);
        $u = $stmt->fetch();
        if (!$u) {
            send_error('not found', 404);
        }
        $stmt = $pdo->prepare(
            "SELECT * FROM posts WHERE user_id = ? AND reply_to IS NULL
             ORDER BY created_at DESC LIMIT 100"
        );
        $stmt->execute([(int) $u['id']]);
        $posts = [];
        foreach ($stmt->fetchAll() as $p) {
            $posts[] = post_public($pdo, $p, $meId);
        }
        send_json([
            'user'  => user_public($pdo, $u, $meId),
            'posts' => $posts,
        ]);
    }

    /* ---- follow / friend / connect ---------------------------------- */
    if (count($parts) === 3 && $parts[0] === 'user' && $parts[2] === 'follow' && $method === 'POST') {
        $stmt = $pdo->prepare("SELECT * FROM users WHERE username = ?");
        $stmt->execute([$parts[1]]);
        $target = $stmt->fetch();
        if (!$target || (int) $target['id'] === $meId) {
            send_error('invalid target');
        }
        $targetId = (int) $target['id'];
        $reciprocal = in_array(PLATFORM_EDGE, ['friend', 'connect'], true);
        $now = time();

        $stmt = $pdo->prepare("SELECT 1 FROM edges WHERE follower_id = ? AND followee_id = ?");
        $stmt->execute([$meId, $targetId]);
        if ($stmt->fetch()) {
            $del = $pdo->prepare("DELETE FROM edges WHERE follower_id = ? AND followee_id = ?");
            $del->execute([$meId, $targetId]);
            if ($reciprocal) {
                $del->execute([$targetId, $meId]);
            }
            $linked = false;
        } else {
            $ins = $pdo->prepare(
                "INSERT IGNORE INTO edges(follower_id, followee_id, created_at) VALUES(?, ?, ?)"
            );
            $ins->execute([$meId, $targetId, $now]);
            if ($reciprocal) {
                $ins->execute([$targetId, $meId, $now]);
            }
            $linked = true;
        }
        send_json(['linked' => $linked]);
    }

    /* ---- search ------------------------------------------------------ */
    if ($parts === ['search'] && $method === 'GET') {
        $term = '%' . ($_GET['q'] ?? '') . '%';
        $stmt = $pdo->prepare(
            "SELECT * FROM users WHERE username LIKE ? OR display_name LIKE ? LIMIT 25"
        );
        $stmt->execute([$term, $term]);
        $out = [];
        foreach ($stmt->fetchAll() as $r) {
            $out[] = user_public($pdo, $r, $meId);
        }
        send_json($out);
    }

    /* ---- suggestions ------------------------------------------------- */
    if ($parts === ['suggestions'] && $method === 'GET') {
        $stmt = $pdo->prepare(
            "SELECT * FROM users
             WHERE id <> ? AND id NOT IN (SELECT followee_id FROM edges WHERE follower_id = ?)
             ORDER BY RAND() LIMIT 5"
        );
        $stmt->execute([$meId, $meId]);
        $out = [];
        foreach ($stmt->fetchAll() as $r) {
            $out[] = user_public($pdo, $r, $meId);
        }
        send_json($out);
    }

    /* ---- update own profile ----------------------------------------- */
    if ($parts === ['me'] && $method === 'POST') {
        $data = read_json_body();
        $allowed = ['display_name', 'bio', 'headline', 'location', 'company'];
        $fields = [];
        foreach ($allowed as $f) {
            if (array_key_exists($f, $data)) {
                $fields[$f] = mb_substr((string) $data[$f], 0, 500);
            }
        }
        if (array_key_exists('avatar', $data)) {
            // '' clears the avatar (back to initials); otherwise must be a real upload.
            if ($data['avatar'] === '' || $data['avatar'] === null) {
                $fields['avatar'] = null;
            } else {
                $av = clean_image_ref((string) $data['avatar']);
                if ($av !== null) {
                    $fields['avatar'] = $av;
                }
            }
        }
        if ($fields) {
            $sets = implode(', ', array_map(fn($k) => "$k = ?", array_keys($fields)));
            $vals = array_values($fields);
            $vals[] = $meId;
            $stmt = $pdo->prepare("UPDATE users SET $sets WHERE id = ?");
            $stmt->execute($vals);
        }
        $stmt = $pdo->prepare("SELECT * FROM users WHERE id = ?");
        $stmt->execute([$meId]);
        send_json(user_public($pdo, $stmt->fetch(), $meId));
    }

    /* ---- admin: toggle registration --------------------------------- */
    if ($parts === ['admin', 'registration'] && $method === 'POST') {
        if (!$me['is_admin']) {
            send_error('forbidden', 403);
        }
        $data = read_json_body();
        $open = !empty($data['open']);
        set_setting($pdo, 'registration_open', $open ? '1' : '0');
        send_json(['registration_open' => $open]);
    }

    send_error('unknown endpoint: /' . implode('/', $parts), 404);
}

/* ------------------------------------------------------------------ *
 * Handlers
 * ------------------------------------------------------------------ */

function api_create_post(PDO $pdo, array $me): void
{
    $data = read_json_body();
    $content = trim((string) ($data['content'] ?? ''));
    $image = clean_image_ref($data['image'] ?? null);
    if ($content === '' && $image === null) {
        send_error('post cannot be empty');
    }
    if (mb_strlen($content) > PLATFORM_MAX_LEN) {
        send_error('post exceeds ' . PLATFORM_MAX_LEN . ' characters');
    }
    $stmt = $pdo->prepare(
        "INSERT INTO posts(user_id, content, image, created_at) VALUES(?, ?, ?, ?)"
    );
    $stmt->execute([(int) $me['id'], $content, $image, time()]);
    $id = (int) $pdo->lastInsertId();
    $stmt = $pdo->prepare("SELECT * FROM posts WHERE id = ?");
    $stmt->execute([$id]);
    send_json(post_public($pdo, $stmt->fetch(), (int) $me['id']));
}

function api_upload(array $me): void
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
    // Trust the file's actual contents, never the client-supplied type/name.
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

function api_save_company(PDO $pdo, int $meId, ?int $id): void
{
    $d = read_json_body();
    $name = trim((string) ($d['name'] ?? ''));
    if ($name === '') {
        send_error('a company name is required');
    }
    $industry = trim((string) ($d['industry'] ?? ''));
    $tagline  = trim((string) ($d['tagline'] ?? ''));
    $about    = trim((string) ($d['about'] ?? ''));
    $location = trim((string) ($d['location'] ?? ''));
    $website  = trim((string) ($d['website'] ?? ''));
    $logo     = clean_image_ref($d['logo'] ?? null);
    $now = time();

    if ($id === null) {
        $slug = company_unique_slug($pdo, slugify($name));
        $stmt = $pdo->prepare(
            "INSERT INTO companies(slug, name, industry, tagline, about, logo, location, website, owner_id, created_at)
             VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        );
        $stmt->execute([$slug, $name, $industry, $tagline, $about, $logo, $location, $website, $meId, $now]);
        $id = (int) $pdo->lastInsertId();
        $pdo->prepare("INSERT IGNORE INTO company_followers(user_id, company_id, created_at) VALUES(?, ?, ?)")
            ->execute([$meId, $id, $now]);
    } else {
        $stmt = $pdo->prepare("SELECT * FROM companies WHERE id = ?");
        $stmt->execute([$id]);
        $c = $stmt->fetch();
        if (!$c) {
            send_error('company not found', 404);
        }
        if ((int) $c['owner_id'] !== $meId) {
            send_error('only the page owner can edit it', 403);
        }
        $stmt = $pdo->prepare(
            "UPDATE companies SET name=?, industry=?, tagline=?, about=?, logo=?, location=?, website=? WHERE id=?"
        );
        $stmt->execute([$name, $industry, $tagline, $about, $logo ?? $c['logo'], $location, $website, $id]);
    }
    $stmt = $pdo->prepare("SELECT * FROM companies WHERE id = ?");
    $stmt->execute([$id]);
    send_json(company_public($pdo, $stmt->fetch(), $meId));
}

function api_company_post(PDO $pdo, int $meId, int $companyId): void
{
    $stmt = $pdo->prepare("SELECT * FROM companies WHERE id = ?");
    $stmt->execute([$companyId]);
    $c = $stmt->fetch();
    if (!$c) {
        send_error('company not found', 404);
    }
    if ((int) $c['owner_id'] !== $meId) {
        send_error('only the page owner can post as this company', 403);
    }
    $d = read_json_body();
    $content = trim((string) ($d['content'] ?? ''));
    $image = clean_image_ref($d['image'] ?? null);
    if ($content === '' && $image === null) {
        send_error('post cannot be empty');
    }
    if (mb_strlen($content) > PLATFORM_MAX_LEN) {
        send_error('post exceeds ' . PLATFORM_MAX_LEN . ' characters');
    }
    $stmt = $pdo->prepare(
        "INSERT INTO posts(user_id, company_id, content, image, created_at) VALUES(?, ?, ?, ?, ?)"
    );
    $stmt->execute([$meId, $companyId, $content, $image, time()]);
    $id = (int) $pdo->lastInsertId();
    $stmt = $pdo->prepare("SELECT * FROM posts WHERE id = ?");
    $stmt->execute([$id]);
    send_json(post_public($pdo, $stmt->fetch(), $meId));
}

function api_register(PDO $pdo): void
{
    $data = read_json_body();
    if (($data['platform'] ?? null) !== PLATFORM_KEY) {
        send_error('unknown platform');
    }
    if (get_setting($pdo, 'registration_open', '1') !== '1') {
        send_error('registration is closed on this platform', 403);
    }
    $username = strtolower(ltrim(trim((string) ($data['username'] ?? '')), '@'));
    $display  = trim((string) ($data['display_name'] ?? '')) ?: $username;
    $password = (string) ($data['password'] ?? '');

    if (!preg_match('/^[A-Za-z_][A-Za-z0-9_]*$/', $username) || strlen($username) < 3) {
        send_error('username must be 3+ chars, letters/digits/underscore');
    }
    if (strlen($password) < 4) {
        send_error('password must be at least 4 characters');
    }
    $stmt = $pdo->prepare("SELECT 1 FROM users WHERE LOWER(username) = ?");
    $stmt->execute([$username]);
    if ($stmt->fetch()) {
        send_error('that username is taken');
    }

    $colors = ['#1d9bf0', '#e0245e', '#17bf63', '#794bc4', '#f45d22', '#0a66c2', '#f7b928'];
    $stmt = $pdo->prepare(
        "INSERT INTO users(username, display_name, pw_hash, headline, avatar_color, created_at)
         VALUES(?, ?, ?, ?, ?, ?)"
    );
    $stmt->execute([
        $username,
        $display,
        hash_password($password),
        (string) ($data['headline'] ?? ''),
        $colors[array_rand($colors)],
        time(),
    ]);
    send_json(start_session_for($pdo, (int) $pdo->lastInsertId()));
}

function api_login(PDO $pdo): void
{
    $data = read_json_body();
    // Accept a leading @ (handles are shown with one) and match without regard
    // to case or the column's collation, so any handle logs in reliably even on
    // a case-sensitive database.
    $username = strtolower(ltrim(trim((string) ($data['username'] ?? '')), '@'));
    $password = (string) ($data['password'] ?? '');
    $stmt = $pdo->prepare("SELECT * FROM users WHERE LOWER(username) = ? LIMIT 1");
    $stmt->execute([$username]);
    $u = $stmt->fetch();
    if (!$u || !verify_password($password, $u['pw_hash'])) {
        send_error('invalid username or password', 401);
    }
    send_json(start_session_for($pdo, (int) $u['id']));
}
