#!/usr/bin/env php
<?php
/**
 * ripple_skins command line tool — assign Roundcube themes from scripts.
 *
 * Run from the Roundcube folder as the web server user, e.g.
 *   sudo -u www-data plugins/ripple_skins/bin/ripple-skins.sh assign ceo@contoso.rpl outlook
 */

define('INSTALL_PATH', realpath(__DIR__ . '/../../..') . '/');

require_once INSTALL_PATH . 'program/include/clisetup.php';
require_once __DIR__ . '/../ripple_skins_store.php';

$usage = <<<TXT
Usage: ripple-skins.sh <command> [args]

  list                         Show default, lock state, accounts and rules
  skins                        List installed themes
  show <account>               Which theme an account gets, and why
  default <theme|none>         Set (or clear) the default theme
  lock <on|off>                Stop / allow users changing their own theme
  assign <account> <theme>     Assign a theme to one account
  unassign <account>           Remove an account assignment
  rule-add <pattern> <theme>   Append a rule (wildcards * ? or /regex/)
  rule-del <pattern>           Remove a rule
  rules-clear                  Remove all rules
  import <file.json>           Replace all settings from a JSON file
  export                       Print current settings as JSON

TXT;

$rc = rcube::get_instance();
$plugin_config = __DIR__ . '/../config.inc.php';
if (is_readable($plugin_config)) {
    $rc->config->load_from_file($plugin_config);
}

$file  = $rc->config->get('ripple_skins_file') ?: INSTALL_PATH . 'config/ripple_skins.json';
$store = new ripple_skins_store($file);
$data  = $store->load();
$skins = ripple_skins_store::available_skins(INSTALL_PATH, (array) $rc->config->get('skins_allowed', []));

$args = array_slice($argv, 1);
$cmd  = array_shift($args);

$fail = function ($msg) { fwrite(STDERR, "Error: $msg\n"); exit(1); };
$need_skin = function ($skin) use ($skins, $fail) {
    if (!isset($skins[$skin])) {
        $fail("unknown theme '$skin' (installed: " . implode(', ', array_keys($skins)) . ')');
    }
};
$save = function ($data) use ($store, $fail) {
    $r = $store->save($data);
    if ($r !== true) {
        $fail($r);
    }
    echo "Saved to {$store->file}\n";
};

switch ($cmd) {
    case 'list':
        echo "File:    $file\n";
        echo "Default: " . ($data['default'] ?: '(Roundcube default: ' . $rc->config->get('skin') . ')') . "\n";
        echo "Locked:  " . ($data['lock'] ? 'yes' : 'no') . "\n\nAccounts:\n";
        foreach ($data['users'] as $u => $s) {
            printf("  %-40s %s\n", $u, $s);
        }
        if (empty($data['users'])) echo "  (none)\n";
        echo "\nRules (first match wins):\n";
        foreach ($data['rules'] as $r) {
            printf("  %-40s %s\n", $r['pattern'], $r['skin']);
        }
        if (empty($data['rules'])) echo "  (none)\n";
        break;

    case 'skins':
        foreach ($skins as $name => $title) {
            printf("  %-16s %s\n", $name, $title);
        }
        break;

    case 'show':
        if (empty($args[0])) $fail('account required');
        $r = ripple_skins_store::resolve($data, [$args[0]]);
        echo $r ? "{$r['skin']} ({$r['source']}" . ($r['match'] ? ": {$r['match']}" : '') . ")\n"
            : $rc->config->get('skin') . " (Roundcube default)\n";
        break;

    case 'default':
        if (empty($args[0])) $fail('theme or "none" required');
        if ($args[0] == 'none') {
            $data['default'] = null;
        } else {
            $need_skin($args[0]);
            $data['default'] = $args[0];
        }
        $save($data);
        break;

    case 'lock':
        if (!in_array($args[0] ?? '', ['on', 'off'])) $fail('use "lock on" or "lock off"');
        $data['lock'] = $args[0] == 'on';
        $save($data);
        break;

    case 'assign':
        if (count($args) < 2) $fail('usage: assign <account> <theme>');
        $need_skin($args[1]);
        $data['users'][strtolower($args[0])] = $args[1];
        $save($data);
        break;

    case 'unassign':
        if (empty($args[0])) $fail('account required');
        unset($data['users'][strtolower($args[0])]);
        $save($data);
        break;

    case 'rule-add':
        if (count($args) < 2) $fail('usage: rule-add <pattern> <theme>');
        $need_skin($args[1]);
        $data['rules'][] = ['pattern' => $args[0], 'skin' => $args[1]];
        $save($data);
        break;

    case 'rule-del':
        if (empty($args[0])) $fail('pattern required');
        $data['rules'] = array_values(array_filter($data['rules'], function ($r) use ($args) {
            return $r['pattern'] !== $args[0];
        }));
        $save($data);
        break;

    case 'rules-clear':
        $data['rules'] = [];
        $save($data);
        break;

    case 'import':
        if (empty($args[0]) || !is_readable($args[0])) $fail('readable JSON file required');
        $in = json_decode(file_get_contents($args[0]), true);
        if (!is_array($in)) $fail('invalid JSON');
        $in = ripple_skins_store::normalize($in);
        foreach (array_merge([$in['default']], array_values($in['users']), array_column($in['rules'], 'skin')) as $s) {
            if ($s !== null) $need_skin($s);
        }
        $save($in);
        break;

    case 'export':
        echo json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES) . "\n";
        break;

    default:
        echo $usage;
        exit($cmd ? 1 : 0);
}
