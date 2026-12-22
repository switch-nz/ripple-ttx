<?php
/**
 * Router for the PHP built-in server:  php -S 0.0.0.0:8090 router.php
 * Sends /api/* to the API front controller; everything else is static.
 */
$uri = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if ($uri === '/api' || strpos($uri, '/api/') === 0) {
    require __DIR__ . '/api.php';
    return true;
}
return false;
