<?php
/**
 * Plugin Name: RIPPLE guard
 * Description: Lets a team run its own website without reaching the server or the facilitator's account.
 *
 * ripple-wp-content puts this in mu-plugins, so it can't be switched off from the dashboard. A team's login is an
 * administrator: it can change pages, news, menus, settings and people. It can't add or edit code, because every site
 * on the server runs as the same user. The facilitator's account has no limits.
 */
add_filter('map_meta_cap', function ($caps, $cap, $user_id, $args) {
    $owner = get_user_by('login', RIPPLE_FACILITATOR);
    if (!$owner || (int) $user_id === $owner->ID) {
        return $caps;
    }
    $code = ['install_plugins', 'upload_plugins', 'edit_plugins', 'update_plugins', 'delete_plugins', 'install_themes', 'upload_themes',
             'edit_themes', 'update_themes', 'delete_themes', 'edit_files', 'update_core', 'unfiltered_upload'];
    $people = ['edit_user', 'delete_user', 'remove_user', 'promote_user'];
    if (in_array($cap, $code, true) || (in_array($cap, $people, true) && (int) ($args[0] ?? 0) === $owner->ID)) {
        return ['do_not_allow'];
    }
    return $caps;
}, 10, 4);

// Uploads stay in this site's own folder, whatever the settings say
add_filter('pre_option_upload_path', fn() => '');
add_filter('pre_option_upload_url_path', fn() => '');
