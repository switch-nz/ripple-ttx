# Webmail themes

Outlook and Gmail style skins for Roundcube (`skins/`), and a plugin that lets an admin set the theme per account
(`plugins/ripple_skins/`). Each has its own README.

**Plugs in:** `platform-build/provision/scripts/40-roundcube.sh`, at mail.rpl. It installs skins only.

## What's left
1. **Roundcube 1.7.** Both skins load and show the inbox without errors. A stray flag and bin icon appear under the message list in both.
   Still to check: reading, writing, settings, dark mode, phones, and the plugin.
2. Add an installer step for the plugin: copy it, enable it, set the admin account, create `config/ripple_skins.json`.
3. Let the control panel load a theme set per exercise (the plugin has a command-line `import`).
