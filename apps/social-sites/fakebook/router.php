<?php
/**
 * Router for the PHP built-in web server:
 *
 *     php -S 0.0.0.0:8081 router.php
 *
 * Sends /api/* to the API front controller and lets the built-in server serve
 * every other path (index.html, common.js, ...) as a static file.
 */

$uri = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);

if ($uri === '/api' || strpos($uri, '/api/') === 0) {
    require __DIR__ . '/api.php';
    return true;
}

// Let the built-in server serve the requested static file as-is.
return false;
