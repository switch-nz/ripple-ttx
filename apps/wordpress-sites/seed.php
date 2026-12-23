<?php
/**
 * Fills a WordPress site from a folder in content/. Run by ripple-wp-content:
 *     wp --user=<administrator> eval-file seed.php <content folder>
 * A site that someone has written in already is left alone.
 */
$dir = rtrim($args[0], '/');
$site = json_decode(file_get_contents("$dir/site.json"), true, 512, JSON_THROW_ON_ERROR);
$own = ['hello-world', 'sample-page', 'privacy-policy'];

if (get_option('ripple_site') !== false) {
    WP_CLI::log('    has its content already');
    return;
}
$posts = get_posts(['post_type' => ['post', 'page'], 'post_status' => 'any', 'numberposts' => -1]);
foreach ($posts as $p) {
    if (!in_array($p->post_name, $own, true)) {
        WP_CLI::log('    has its own pages, left as it is');
        return;
    }
}
foreach ($posts as $p) {
    wp_delete_post($p->ID, true);
}

// The menu links by address, so a page's address is its slug
$add = function (array $post) {
    $id = wp_insert_post(wp_slash($post + ['post_status' => 'publish', 'comment_status' => 'closed', 'ping_status' => 'closed']), true);
    if (is_wp_error($id)) {
        WP_CLI::error($post['post_title'] . ': ' . $id->get_error_message());
    }
    return $id;
};
$html = fn($text) => "<!-- wp:html -->\n" . trim($text) . "\n<!-- /wp:html -->";

$home = $add(['post_type' => 'page', 'post_title' => 'Home', 'post_name' => 'home', 'post_content' => $html(file_get_contents("$dir/home.html"))]);
$news = $add(['post_type' => 'page', 'post_title' => $site['news_title'] ?? 'News', 'post_name' => 'news']);
foreach ($site['pages'] as $p) {
    $add(['post_type' => 'page', 'post_title' => $p['title'], 'post_name' => $p['slug'], 'post_excerpt' => $p['intro'],
          'post_content' => $html(file_get_contents("$dir/pages/{$p['slug']}.html"))]);
}
wp_insert_term('Alerts', 'category', ['slug' => 'alerts', 'description' => 'The newest alert is shown across the top of every page for three days.']);
foreach ($site['news'] as $n) {
    $text = implode("\n\n", array_map(fn($t) => "<!-- wp:paragraph -->\n<p>" . esc_html($t) . "</p>\n<!-- /wp:paragraph -->", $n['text']));
    $add(['post_type' => 'post', 'post_title' => $n['title'], 'post_content' => $text, 'post_date' => wp_date('Y-m-d 09:00:00', time() - $n['days'] * DAY_IN_SECONDS),
          'meta_input' => ['_ripple_days_ago' => $n['days']]]);
}
unset($site['pages'], $site['news']);

switch_theme('ripple-org');
update_option('ripple_site', wp_json_encode($site));
update_option('show_on_front', 'page');
update_option('page_on_front', $home);
update_option('page_for_posts', $news);
update_option('blogname', $site['title']);
update_option('blogdescription', $site['tagline'] ?? '');
update_option('default_comment_status', 'closed');
update_option('uploads_use_yearmonth_folders', 0);
flush_rewrite_rules();
WP_CLI::log('    content added: ' . $site['title']);
