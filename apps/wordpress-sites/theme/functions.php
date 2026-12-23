<?php
/**
 * RIPPLE organisation theme.
 *
 * What differs between sites is in the "ripple_site" option (from the site's site.json) and in the site/ folder inside
 * this theme (its colours and pictures). ripple-wp-content puts both there. Pages and news are ordinary WordPress pages
 * and posts, so they can be edited during an exercise.
 */

function ripple_site($key, $default = '') {
    static $site = null;
    if ($site === null) {
        $site = json_decode((string) get_option('ripple_site', '{}'), true) ?: [];
    }
    return $site[$key] ?? $default;
}

add_action('after_setup_theme', function () {
    add_theme_support('title-tag');
    add_theme_support('post-thumbnails');
    add_theme_support('html5', ['search-form', 'gallery', 'caption', 'style', 'script']);
    add_theme_support('responsive-embeds');
});

// Nothing here may call out: no emoji images, no oEmbed discovery, no feeds in the page head
add_action('init', function () {
    remove_action('wp_head', 'print_emoji_detection_script', 7);
    remove_action('wp_print_styles', 'print_emoji_styles');
    remove_action('wp_head', 'wp_oembed_add_discovery_links');
    remove_action('wp_head', 'wp_generator');
    remove_action('wp_head', 'feed_links', 2);
    remove_action('wp_head', 'feed_links_extra', 3);
});
add_filter('emoji_svg_url', '__return_false');
add_filter('wp_resource_hints', '__return_empty_array');
add_filter('comments_open', '__return_false');
add_filter('show_admin_bar', '__return_false');
add_filter('get_avatar_url', fn() => '');

add_action('wp_enqueue_scripts', function () {
    $dir = get_template_directory();
    $url = get_template_directory_uri();
    $css = '';
    foreach (array_unique([ripple_site('font_head', 'public-sans'), ripple_site('font_body', 'public-sans')]) as $font) {
        if (is_file("$dir/fonts/$font.woff2")) {
            $css .= "@font-face{font-family:'$font';src:url('$url/fonts/$font.woff2') format('woff2');font-weight:100 900;font-display:swap}";
        }
    }
    $css .= sprintf(":root{--head:'%s',system-ui,sans-serif;--body:'%s',system-ui,sans-serif}", ripple_site('font_head', 'public-sans'), ripple_site('font_body', 'public-sans'));
    wp_enqueue_style('ripple-base', "$url/base.css", [], (string) filemtime("$dir/base.css"));
    wp_add_inline_style('ripple-base', $css);
    if (is_file("$dir/site/site.css")) {
        wp_enqueue_style('ripple-site', "$url/site/site.css", ['ripple-base'], (string) filemtime("$dir/site/site.css"));
    }
    wp_enqueue_script('ripple', "$url/site.js", [], (string) filemtime("$dir/site.js"), true);
});

add_filter('body_class', function ($classes) {
    $classes[] = 'layout-' . sanitize_html_class(ripple_site('layout', 'standard'));
    return $classes;
});

/** A picture in the site's own folder. */
function ripple_art($file) {
    return esc_url(get_template_directory_uri() . '/site/art/' . $file);
}

add_action('wp_head', function () {
    printf('<link rel="icon" href="%s" type="image/svg+xml">' . "\n", ripple_art('icon.svg'));
    if (ripple_site('tagline')) {
        printf('<meta name="description" content="%s">' . "\n", esc_attr(ripple_site('tagline')));
    }
});

// Pages are written with {{art}}/picture.svg, so they work at any address a site is given
add_filter('the_content', fn($html) => str_replace('{{art}}', get_template_directory_uri() . '/site/art', $html), 5);

/* ---- dates. The news that comes with a site is always "3 days ago", however long ago the server was built. */

// The server's own time zone, which the setup wizard sets
add_filter('pre_option_timezone_string', function ($value) {
    $zone = preg_replace('#^.*/zoneinfo/#', '', (string) @readlink('/etc/localtime'));
    return in_array($zone, timezone_identifiers_list(DateTimeZone::ALL_WITH_BC), true) ? $zone : $value;
});

function ripple_day($days) {
    return current_datetime()->modify(sprintf('%+d days', $days));
}
add_filter('get_the_date', function ($date, $format, $post) {
    $ago = get_post_meta($post->ID ?? 0, '_ripple_days_ago', true);
    return $ago === '' ? $date : wp_date($format ?: get_option('date_format'), ripple_day(-(int) $ago)->getTimestamp());
}, 10, 3);

// [when days="3" format="l j F"]  a date that many days from today
add_shortcode('when', function ($a) {
    $a = shortcode_atts(['days' => 0, 'format' => 'l j F'], $a);
    return esc_html(wp_date($a['format'], ripple_day((int) $a['days'])->getTimestamp()));
});

/* ---- building blocks for pages */

// [news count="3" pictures="yes"]
add_shortcode('news', function ($a) {
    $a = shortcode_atts(['count' => 3], $a);
    $out = '';
    foreach (get_posts(['numberposts' => (int) $a['count']]) as $p) {
        $out .= sprintf('<li><a href="%s"><span class="date">%s</span><span class="what">%s</span></a></li>',
            esc_url(get_permalink($p)), esc_html(get_the_date('j F Y', $p)), esc_html(get_the_title($p)));
    }
    return $out ? "<ul class=\"newslist\">$out</ul>" : '';
});

// [products category="Kitchen" count="4"]  from "products" in site.json
add_shortcode('products', function ($a) {
    $a = shortcode_atts(['category' => '', 'count' => 99], $a);
    $list = array_filter(ripple_site('products', []), fn($p) => !$a['category'] || $p['category'] === $a['category']);
    $out = '';
    foreach (array_slice($list, 0, (int) $a['count']) as $p) {
        $out .= sprintf('<article class="product" data-category="%s"><div class="pic"><img src="%s" alt="%s" loading="lazy" width="400" height="400"></div>'
            . '<h3>%s</h3><p>%s</p><div class="buy"><b>%s</b><button type="button" data-add="%s" data-price="%s">Add to basket</button></div></article>',
            esc_attr($p['category']), ripple_art($p['art']), esc_attr($p['name']), esc_html($p['name']), esc_html($p['about']),
            esc_html(number_format($p['price'], 2)), esc_attr($p['name']), esc_attr($p['price']));
    }
    return "<div class=\"products\">$out</div>";
});

/**
 * [board id="departures" count="8"]  a timetable from "boards" in site.json, worked out from the clock.
 * Each row happens every day at its "at" time. "late" adds minutes.
 */
add_shortcode('board', function ($a) {
    $a = shortcode_atts(['id' => '', 'count' => 8], $a);
    $board = ripple_site('boards', [])[$a['id']] ?? null;
    if (!$board) {
        return '';
    }
    $now = current_datetime();
    $words = $board['words'];
    $rows = [];
    foreach ($board['rows'] as $r) {
        foreach ([0, 1] as $day) {
            $due = $now->modify("+$day day")->modify($r['at']);
            $real = $due->modify('+' . (int) ($r['late'] ?? 0) . ' minutes');
            $mins = ($real->getTimestamp() - $now->getTimestamp()) / 60;
            if ($mins < -(int) ($board['keep'] ?? 20)) {
                continue;
            }
            [$status, $tone] = [$words['later'], 'ok'];
            if ($mins < 0) {
                [$status, $tone] = [$words['done'], 'done'];
            } elseif (isset($words['soon']) && $mins <= $words['soon_mins']) {
                [$status, $tone] = [$words['soon'], 'go'];
            } elseif (isset($words['next']) && $mins <= $words['next_mins']) {
                [$status, $tone] = [$words['next'], 'go'];
            } elseif (!empty($r['late'])) {
                [$status, $tone] = [$words['late'] . ' ' . $real->format('H:i'), 'late'];
            }
            $rows[$due->getTimestamp() . $r['cells'][0]] = [$due, $r['cells'], $status, $tone];
            break;
        }
    }
    ksort($rows);
    $out = '';
    foreach (array_slice($rows, 0, (int) $a['count']) as [$due, $cells, $status, $tone]) {
        $day = $due->format('Ymd') === $now->format('Ymd') ? '' : ' <small>tomorrow</small>';
        $out .= '<tr><td class="time">' . $due->format('H:i') . $day . '</td>';
        foreach ($cells as $c) {
            $out .= '<td>' . esc_html($c) . '</td>';
        }
        $out .= "<td><span class=\"state $tone\">" . esc_html($status) . '</span></td></tr>';
    }
    $head = '';
    foreach (array_merge([$board['time']], $board['columns'], ['Status']) as $h) {
        $head .= '<th scope="col">' . esc_html($h) . '</th>';
    }
    return "<div class=\"scroll\"><table class=\"board\"><thead><tr>$head</tr></thead><tbody>$out</tbody></table></div>"
        . '<p class="fine">Updated ' . esc_html($now->format('H:i')) . '</p>';
});

/** The newest post in the Alerts category, for the strip across the top of every page. */
function ripple_alert() {
    $posts = get_posts(['numberposts' => 1, 'category_name' => 'alerts', 'date_query' => [['after' => '3 days ago']]]);
    return $posts[0] ?? null;
}

/** A link in site.json: "/pages/", "https://..." or "#part". */
function ripple_link($href) {
    return esc_url(str_starts_with($href, '/') ? home_url($href) : $href);
}

function ripple_links($links) {
    foreach ($links as [$label, $href]) {
        $path = '/' . trim((string) wp_parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH), '/') . '/';
        $here = trim($href, '/') !== '' && str_starts_with($path, '/' . trim($href, '/') . '/');
        printf('<li><a href="%s"%s>%s</a></li>', ripple_link($href), $here ? ' aria-current="page"' : '', esc_html($label));
    }
}
