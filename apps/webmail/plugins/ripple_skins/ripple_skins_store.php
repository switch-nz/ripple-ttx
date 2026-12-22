<?php

/**
 * Storage and resolution logic for the ripple_skins plugin.
 *
 * Assignments are kept in a small JSON file so they can be edited from the
 * admin page, from the CLI, or baked into a platform image:
 *
 * {
 *   "default": "outlook",            // skin for everyone not matched below (null = Roundcube's $config['skin'])
 *   "lock": true,                    // users cannot pick their own skin
 *   "users": {"ceo@contoso.rpl": "outlook"},
 *   "rules": [{"pattern": "*@fabrikam.rpl", "skin": "gmail"}]
 * }
 *
 * Resolution order: exact account > first matching rule > default.
 */
class ripple_skins_store
{
    const DEFAULTS = ['default' => null, 'lock' => true, 'users' => [], 'rules' => []];

    public $file;

    public function __construct($file)
    {
        $this->file = $file;
    }

    /**
     * Read the assignment file (missing file = empty configuration)
     */
    public function load()
    {
        $data = self::DEFAULTS;

        if (is_readable($this->file)) {
            $json = json_decode((string) file_get_contents($this->file), true);
            if (is_array($json)) {
                $data = array_merge($data, array_intersect_key($json, self::DEFAULTS));
            }
        }

        return self::normalize($data);
    }

    /**
     * Atomically write the assignment file
     *
     * @return bool|string True on success, error message otherwise
     */
    public function save(array $data)
    {
        $data = self::normalize($data);
        $dir  = dirname($this->file);
        $json = json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . "\n";

        if (!is_dir($dir)) {
            return "Folder does not exist: {$dir}";
        }

        // Folder not writable but the file is: rewrite the file in place (under a lock)
        if (!is_writable($dir)) {
            if (!file_exists($this->file) || !is_writable($this->file)) {
                return "Not writable: {$this->file}";
            }

            $fp = @fopen($this->file, 'c');
            if (!$fp || !flock($fp, LOCK_EX)) {
                return "Could not lock {$this->file}";
            }
            $ok = ftruncate($fp, 0) && fwrite($fp, $json) === strlen($json) && fflush($fp);
            flock($fp, LOCK_UN);
            fclose($fp);

            return $ok ? true : "Could not write {$this->file}";
        }

        if (file_exists($this->file) && !is_writable($this->file)) {
            return "Not writable: {$this->file}";
        }

        // Folder writable: write a temp file and swap it in atomically
        $tmp  = $this->file . '.tmp' . getmypid();

        if (file_put_contents($tmp, $json, LOCK_EX) === false) {
            return "Could not write {$tmp}";
        }

        // Keep the existing file's owner, group and mode (e.g. when the CLI runs as root,
        // the web server must still be able to write the file afterwards)
        if (file_exists($this->file) && ($st = @stat($this->file))) {
            @chmod($tmp, $st['mode'] & 0777);
            if (function_exists('posix_geteuid') && posix_geteuid() === 0) {
                @chown($tmp, $st['uid']);
                @chgrp($tmp, $st['gid']);
            }
        }
        else {
            @chmod($tmp, 0640);
        }

        if (!rename($tmp, $this->file)) {
            @unlink($tmp);
            return "Could not replace {$this->file}";
        }

        return true;
    }

    /**
     * Clean up a data structure (lowercase accounts, drop empty entries)
     */
    public static function normalize(array $data)
    {
        $out = self::DEFAULTS;

        $out['default'] = isset($data['default']) && $data['default'] !== '' ? (string) $data['default'] : null;
        $out['lock']    = !empty($data['lock']);

        foreach ((array) ($data['users'] ?? []) as $user => $skin) {
            $user = strtolower(trim((string) $user));
            if ($user !== '' && is_string($skin) && $skin !== '') {
                $out['users'][$user] = $skin;
            }
        }
        ksort($out['users']);

        foreach ((array) ($data['rules'] ?? []) as $rule) {
            if (!empty($rule['pattern']) && !empty($rule['skin'])) {
                $out['rules'][] = ['pattern' => trim((string) $rule['pattern']), 'skin' => (string) $rule['skin']];
            }
        }

        return $out;
    }

    /**
     * Work out which skin applies to an account
     *
     * @param array    $data       Loaded configuration
     * @param string[] $identities Login name and/or email address of the user
     *
     * @return array|null ['skin' => name, 'source' => 'user'|'rule'|'default', 'match' => string]
     */
    public static function resolve(array $data, array $identities)
    {
        $identities = array_values(array_unique(array_filter(array_map(function ($v) {
            return strtolower(trim((string) $v));
        }, $identities))));

        foreach ($identities as $id) {
            if (isset($data['users'][$id])) {
                return ['skin' => $data['users'][$id], 'source' => 'user', 'match' => $id];
            }
        }

        foreach ($data['rules'] as $rule) {
            foreach ($identities as $id) {
                if (self::match($rule['pattern'], $id)) {
                    return ['skin' => $rule['skin'], 'source' => 'rule', 'match' => $rule['pattern']];
                }
            }
        }

        if (!empty($data['default'])) {
            return ['skin' => $data['default'], 'source' => 'default', 'match' => ''];
        }

        return null;
    }

    /**
     * Match an account against a rule pattern.
     * Glob syntax (* ? [abc]) by default; /.../ for a regular expression.
     */
    public static function match($pattern, $subject)
    {
        $pattern = trim($pattern);

        if (strlen($pattern) > 2 && $pattern[0] == '/' && substr($pattern, -1) == '/') {
            return @preg_match($pattern . 'i', $subject) === 1;
        }

        return fnmatch(strtolower($pattern), strtolower($subject), FNM_NOESCAPE);
    }

    /**
     * Installed skins usable for assignment: [name => display name]
     */
    public static function available_skins($install_path, $allowed = [])
    {
        $skins = [];

        foreach (glob(rtrim($install_path, '/') . '/skins/*/meta.json') ?: [] as $meta) {
            $name = basename(dirname($meta));
            if (!preg_match('/^[a-z0-9_-]+$/i', $name)) {
                continue;
            }
            if (!empty($allowed) && !in_array($name, (array) $allowed)) {
                continue;
            }
            $info = json_decode((string) file_get_contents($meta), true);
            $skins[$name] = !empty($info['name']) ? $info['name'] : ucfirst($name);
        }

        ksort($skins);

        return $skins;
    }
}
