<?php

$labels = [];
$labels['menutitle']     = 'Mailbox themes';
$labels['general']       = 'General';
$labels['defaulttheme']  = 'Default theme';
$labels['systemdefault'] = 'Roundcube default ($skin)';
$labels['lock']          = 'Lock themes';
$labels['lockhint']      = 'Users cannot change their own theme. When off, an assigned theme only applies until the user picks one in Preferences.';
$labels['accounts']      = 'Accounts';
$labels['accountshint']  = 'Accounts that have logged in at least once, plus any assigned below. An account setting beats any rule.';
$labels['account']       = 'Account';
$labels['theme']         = 'Assigned theme';
$labels['effective']     = 'Theme in use';
$labels['inherit']       = '— Rules / default —';
$labels['viauser']       = 'assigned to this account';
$labels['viarule']       = 'rule: $rule';
$labels['viadefault']    = 'default theme';
$labels['viasystem']     = 'Roundcube default';
$labels['lastlogin']     = 'Last login';
$labels['neverloggedin'] = 'Not logged in yet';
$labels['noaccounts']    = 'No accounts yet.';
$labels['addaccount']    = 'Assign an account that has not logged in yet';
$labels['addhint']       = 'Use the login name or email address exactly as the user signs in.';
$labels['rules']         = 'Rules';
$labels['ruleshint']     = 'One rule per line: pattern, then theme. First match wins. Patterns use wildcards (* and ?) or /regex/. Lines starting with # are ignored.';
$labels['skinnames']     = 'Theme names: $skins.';

$messages = [];
$messages['badrules']    = 'Rules not saved: lines $lines need a pattern followed by an installed theme name.';
$messages['notwritable'] = 'Could not save: the web server cannot write $file. See the instructions at the top of this page.';
$messages['storagenotice'] = 'Saving is not set up yet: the web server runs as "$user" and cannot write $file. Run this on the server, then reload this page:';
