<?php

/**
 * RIPPLE skin assignment
 *
 * Lets an administrator decide which skin (theme) each account gets:
 * per-account assignments, wildcard/regex rules (e.g. *@fabrikam.rpl)
 * and a default, optionally locking users out of changing it.
 *
 * Managed from Settings > Mailbox themes (admins only) or bin/ripple-skins.sh.
 *
 * @license GNU GPLv3+
 */
class ripple_skins extends rcube_plugin
{
    public $task = '.*';

    /** @var rcmail */
    private $rc;

    /** @var ripple_skins_store */
    private $store;

    private $data;

    private $applied;

    public function init()
    {
        require_once __DIR__ . '/ripple_skins_store.php';

        $this->rc = rcmail::get_instance();
        $this->load_config();

        $file = $this->rc->config->get('ripple_skins_file') ?: RCUBE_INSTALL_PATH . 'config/ripple_skins.json';
        $this->store = new ripple_skins_store($file);
        $this->data  = $this->store->load();

        $this->apply();

        // Roundcube resets to the system skin while logging out; put the login look back
        $this->add_hook('logout_after', [$this, 'logout_after']);

        if ($this->rc->task == 'settings' && !empty($_SESSION['user_id'])) {
            if ($this->is_admin()) {
                $this->add_texts('localization/');
                $this->add_hook('settings_actions', [$this, 'settings_actions']);
                $this->register_action('plugin.ripple_skins', [$this, 'admin_page']);
                $this->register_action('plugin.ripple_skins-save', [$this, 'admin_save']);
                $this->include_stylesheet('ripple_skins.css');
            }
        }
    }

    /**
     * Switch the current request to the skin assigned to this user
     */
    private function apply()
    {
        $skin = null;

        if (!empty($_SESSION['user_id']) && $this->rc->user && $this->rc->user->ID) {
            $resolved = ripple_skins_store::resolve($this->data, $this->identities());

            if ($this->data['lock']) {
                // Hide the skin chooser in Preferences and ignore saved choices
                $dont_override = (array) $this->rc->config->get('dont_override', []);
                if (!in_array('skin', $dont_override)) {
                    $dont_override[] = 'skin';
                    $this->rc->config->set('dont_override', $dont_override);
                }
            }
            else {
                // Not locked: a user's own saved choice wins over the admin assignment
                $prefs = $this->rc->user->get_prefs();
                if (!empty($prefs['skin'])) {
                    $resolved = null;
                }
            }

            if ($resolved && $this->skin_exists($resolved['skin'])) {
                $skin = $this->applied = $resolved['skin'];

                // Remember it so the login page on this browser uses the same look
                if ($this->rc->config->get('ripple_skins_login_remember', true)
                    && ($_COOKIE['ripple_skin'] ?? '') !== $skin
                ) {
                    rcube_utils::setcookie('ripple_skin', $skin, time() + 365 * 86400);
                }
            }
        }
        else if (in_array($this->rc->task, ['login', 'logout'])) {
            $skin = $this->login_skin();
        }

        $this->set_skin($skin);
    }

    /**
     * Skin for the login page: last one used on this browser, else the admin default
     */
    private function login_skin()
    {
        if ($this->rc->config->get('ripple_skins_login_remember', true)) {
            $cookie = $this->applied ?: ($_COOKIE['ripple_skin'] ?? '');
            if ($this->skin_exists($cookie)) {
                return $cookie;
            }
        }

        if (!empty($this->data['default']) && $this->skin_exists($this->data['default'])) {
            return $this->data['default'];
        }

        return null;
    }

    private function set_skin($skin)
    {
        if (!$skin) {
            return;
        }

        if ($skin !== $this->rc->config->get('skin')) {
            $this->rc->config->set('skin', $skin);
        }

        if ($this->rc->output instanceof rcmail_output_html) {
            $this->rc->output->set_skin($skin);
        }
    }

    public function logout_after($args)
    {
        $this->set_skin($this->login_skin());

        return $args;
    }

    private function identities()
    {
        return [$this->rc->get_user_name(), $this->rc->get_user_email()];
    }

    private function skin_exists($skin)
    {
        return is_string($skin) && preg_match('/^[a-z0-9_-]+$/i', $skin)
            && is_readable(RCUBE_INSTALL_PATH . "skins/$skin/meta.json");
    }

    private function is_admin()
    {
        $admins = array_map('strtolower', (array) $this->rc->config->get('ripple_skins_admins', []));

        foreach ($this->identities() as $id) {
            if ($id && in_array(strtolower($id), $admins)) {
                return true;
            }
        }

        return false;
    }

    private function skins()
    {
        return ripple_skins_store::available_skins(RCUBE_INSTALL_PATH, (array) $this->rc->config->get('skins_allowed', []));
    }

    // ------------------------------------------------------------------
    // Admin UI
    // ------------------------------------------------------------------

    public function settings_actions($args)
    {
        $args['actions'][] = [
            'action' => 'plugin.ripple_skins',
            'class'  => 'ripple-skins',
            'label'  => 'menutitle',
            'title'  => 'menutitle',
            'domain' => 'ripple_skins',
        ];

        return $args;
    }

    public function admin_page()
    {
        $this->register_handler('plugin.body', [$this, 'admin_form']);
        $this->rc->output->set_pagetitle($this->gettext('menutitle'));
        $this->rc->output->send('plugin');
    }

    public function admin_save()
    {
        $skins = $this->skins();
        $valid = function ($skin) use ($skins) {
            return is_string($skin) && isset($skins[$skin]);
        };

        $data = [
            'default' => null,
            'lock'    => !empty($_POST['_lock']),
            'users'   => [],
            'rules'   => [],
        ];

        $default = rcube_utils::get_input_string('_default', rcube_utils::INPUT_POST);
        if ($valid($default)) {
            $data['default'] = $default;
        }

        // Per-account assignments
        $names   = (array) rcube_utils::get_input_value('_u_name', rcube_utils::INPUT_POST);
        $choices = (array) rcube_utils::get_input_value('_u_skin', rcube_utils::INPUT_POST);
        foreach ($names as $i => $name) {
            $skin = $choices[$i] ?? '';
            if ($name !== '' && $valid($skin)) {
                $data['users'][$name] = $skin;
            }
        }

        $new_user = trim(rcube_utils::get_input_string('_new_user', rcube_utils::INPUT_POST));
        $new_skin = rcube_utils::get_input_string('_new_skin', rcube_utils::INPUT_POST);
        if ($new_user !== '' && $valid($new_skin)) {
            $data['users'][$new_user] = $new_skin;
        }

        // Pattern rules: one "pattern skin" per line
        $errors = [];
        $lines  = preg_split('/\r?\n/', (string) rcube_utils::get_input_string('_rules', rcube_utils::INPUT_POST));
        foreach ($lines as $n => $line) {
            $line = trim($line);
            if ($line === '' || $line[0] == '#') {
                continue;
            }
            if (!preg_match('/^(\S+)\s+(\S+)$/', $line, $m) || !$valid($m[2])) {
                $errors[] = $n + 1;
                continue;
            }
            $data['rules'][] = ['pattern' => $m[1], 'skin' => $m[2]];
        }

        if (!empty($errors)) {
            $this->rc->output->show_message($this->gettext(['name' => 'badrules', 'vars' => ['lines' => implode(', ', $errors)]]), 'error');
        }
        else {
            $result = $this->store->save($data);

            if ($result === true) {
                $this->data = $this->store->load();
                $this->apply(); // so an admin who changed their own theme sees it straight away
                $this->rc->output->show_message('successfullysaved', 'confirmation');
            }
            else {
                rcube::raise_error(['code' => 600, 'file' => __FILE__, 'line' => __LINE__, 'message' => "ripple_skins: $result"], true, false);
                $this->rc->output->show_message($this->gettext(['name' => 'notwritable', 'vars' => ['file' => $this->store->file]]), 'error', null, true, 15);
            }
        }

        $this->admin_page();
    }

    /**
     * If the web server can't save the assignment file, explain exactly how to fix it
     *
     * @return string|null HTML notice, or null when saving will work
     */
    private function storage_notice()
    {
        $file = $this->store->file;
        $dir  = dirname($file);

        if (is_dir($dir) && is_writable($dir) && (!file_exists($file) || is_writable($file))) {
            return null;
        }
        if (file_exists($file) && is_writable($file)) {
            return null;
        }

        $uid  = function_exists('posix_geteuid') ? posix_geteuid() : getmyuid();
        $info = function_exists('posix_getpwuid') ? posix_getpwuid($uid) : null;
        $user = !empty($info['name']) ? $info['name'] : (string) $uid;
        $q    = escapeshellarg($file);

        $cmds = [];
        if (!is_dir($dir)) {
            $cmds[] = 'sudo mkdir -p ' . escapeshellarg($dir);
        }
        $cmds[] = file_exists($file)
            ? "sudo chown $user $q && sudo chmod 640 $q"
            : "sudo install -o $user -m 640 /dev/null $q";

        if (is_readable('/sys/fs/selinux/enforce') && trim((string) file_get_contents('/sys/fs/selinux/enforce')) === '1') {
            $cmds[] = "sudo chcon -t httpd_sys_rw_content_t $q";
        }

        return html::div(['class' => 'boxwarning ripple-skins-notice'],
            html::p(null, rcube::Q($this->gettext(['name' => 'storagenotice', 'vars' => ['user' => $user, 'file' => $file]])))
            . html::tag('pre', null, rcube::Q(implode("\n", $cmds)))
        );
    }

    public function admin_form()
    {
        $skins = $this->skins();
        $data  = $this->data;
        $sys   = $this->rc->default_skin;

        // --- General ----------------------------------------------------
        $select_default = new html_select(['name' => '_default', 'id' => 'rs-default', 'class' => 'custom-select']);
        $select_default->add($this->gettext(['name' => 'systemdefault', 'vars' => ['skin' => $skins[$sys] ?? $sys]]), '');
        foreach ($skins as $name => $title) {
            $select_default->add($title, $name);
        }

        $lock = new html_checkbox(['name' => '_lock', 'id' => 'rs-lock', 'value' => 1, 'class' => 'form-check-input']);

        $general = new html_table(['cols' => 2, 'class' => 'propform']);
        $general->add('title', html::label('rs-default', rcube::Q($this->gettext('defaulttheme'))));
        $general->add(null, $select_default->show((string) $data['default']));
        $general->add('title', html::label('rs-lock', rcube::Q($this->gettext('lock'))));
        $general->add(null, html::div('custom-control custom-switch',
            $lock->show($data['lock'] ? 1 : 0, ['class' => 'custom-control-input'])
            . html::label(['for' => 'rs-lock', 'class' => 'custom-control-label'], '')
        ) . html::div('hint', rcube::Q($this->gettext('lockhint'))));

        // --- Accounts ---------------------------------------------------
        $accounts = [];
        $result   = $this->rc->db->query(
            'SELECT `username`, `last_login` FROM ' . $this->rc->db->table_name('users', true) . ' ORDER BY `username`'
        );
        while ($result && ($row = $this->rc->db->fetch_assoc($result))) {
            $accounts[strtolower($row['username'])] = $row['last_login'];
        }
        foreach ($data['users'] as $user => $skin) {
            if (!array_key_exists($user, $accounts)) {
                $accounts[$user] = null;
            }
        }
        ksort($accounts);

        $users = new html_table(['cols' => 3, 'class' => 'records-table ripple-skins-users', 'id' => 'rs-users']);
        $users->add_header('account', rcube::Q($this->gettext('account')));
        $users->add_header('theme', rcube::Q($this->gettext('theme')));
        $users->add_header('effective', rcube::Q($this->gettext('effective')));

        $inherit = $this->gettext('inherit');
        foreach ($accounts as $user => $last_login) {
            $select = new html_select(['name' => '_u_skin[]', 'class' => 'custom-select']);
            $select->add($inherit, '');
            foreach ($skins as $name => $title) {
                $select->add($title, $name);
            }

            $res = ripple_skins_store::resolve($data, [$user]);

            $effective = $res ? ($skins[$res['skin']] ?? $res['skin']) : ($skins[$sys] ?? $sys);
            $why = !$res ? $this->gettext('viasystem')
                : ($res['source'] == 'user' ? $this->gettext('viauser')
                : ($res['source'] == 'rule' ? $this->gettext(['name' => 'viarule', 'vars' => ['rule' => $res['match']]])
                : $this->gettext('viadefault')));

            $users->add('account', html::span('name', rcube::Q($user))
                . html::div('hint', rcube::Q($last_login ? $this->gettext('lastlogin') . ' ' . $this->rc->format_date($last_login) : $this->gettext('neverloggedin')))
                . html::tag('input', ['type' => 'hidden', 'name' => '_u_name[]', 'value' => $user]));
            $users->add('theme', $select->show($data['users'][$user] ?? ''));
            $users->add('effective', rcube::Q($effective) . html::div('hint', rcube::Q($why)));
        }

        if (empty($accounts)) {
            $users->add(['colspan' => 3, 'class' => 'hint'], rcube::Q($this->gettext('noaccounts')));
        }

        $new_skin = new html_select(['name' => '_new_skin', 'id' => 'rs-new-skin', 'class' => 'custom-select']);
        foreach ($skins as $name => $title) {
            $new_skin->add($title, $name);
        }
        $new_user = new html_inputfield(['name' => '_new_user', 'id' => 'rs-new-user', 'class' => 'form-control',
            'placeholder' => 'user@example.org', 'autocomplete' => 'off']);

        $add = html::div('ripple-skins-add input-group',
            $new_user->show() . $new_skin->show()
        ) . html::div('hint', rcube::Q($this->gettext('addhint')));

        // --- Rules ------------------------------------------------------
        $rules_text = '';
        foreach ($data['rules'] as $rule) {
            $rules_text .= $rule['pattern'] . '  ' . $rule['skin'] . "\n";
        }
        $rules = new html_textarea(['name' => '_rules', 'id' => 'rs-rules', 'rows' => 6, 'class' => 'form-control',
            'spellcheck' => 'false', 'placeholder' => "*@fabrikam.rpl  gmail\nfinance.*  outlook"]);

        $skin_list = implode(', ', array_keys($skins));

        // --- Assemble ---------------------------------------------------
        $form = (string) $this->storage_notice()
            . html::tag('fieldset', null, html::tag('legend', null, rcube::Q($this->gettext('general'))) . $general->show())
            . html::tag('fieldset', null, html::tag('legend', null, rcube::Q($this->gettext('accounts')))
                . html::p('hint', rcube::Q($this->gettext('accountshint')))
                . $users->show() . html::label('rs-new-user', rcube::Q($this->gettext('addaccount'))) . $add)
            . html::tag('fieldset', null, html::tag('legend', null, rcube::Q($this->gettext('rules')))
                . html::p('hint', rcube::Q($this->gettext('ruleshint')) . ' ' . rcube::Q($this->gettext(['name' => 'skinnames', 'vars' => ['skins' => $skin_list]])))
                . $rules->show($rules_text));

        $form = $this->rc->output->form_tag([
            'id'     => 'ripple-skins-form',
            'name'   => 'ripple-skins-form',
            'method' => 'post',
            'action' => './?_task=settings&_action=plugin.ripple_skins-save',
        ], $form);

        $this->rc->output->add_gui_object('ripple_skins_form', 'ripple-skins-form');
        $this->include_script('ripple_skins.js');

        $button = $this->rc->output->button([
            'command' => 'plugin.ripple_skins-save',
            'class'   => 'button mainaction submit',
            'label'   => 'save',
        ]);

        return html::div(['id' => 'prefs-title', 'class' => 'boxtitle'], rcube::Q($this->gettext('menutitle')))
            . html::div(['class' => 'box formcontainer scroller'],
                html::div(['class' => 'boxcontent formcontent'], $form)
                . html::p(['class' => 'formbuttons footerleft'], $button)
            );
    }
}
