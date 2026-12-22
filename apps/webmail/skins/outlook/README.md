# Outlook Web skin for Roundcube

An Outlook-for-the-web style theme for Roundcube 1.6, built as a child skin of
Elastic (so all Elastic features, dark mode and the mobile layout keep working).

What it changes:

- Blue top app bar with app launcher, product name, centred search box and user initials
- Light app rail (Mail / Contacts / Settings) with Fluent-style selection indicator
- "Compose" as a primary button at the top of the folder pane
- Folder pane on a grey canvas; message list and reading pane as rounded white cards
- Two-line message rows: sender, then subject + date; unread = blue bar + blue subject;
  flagged = tinted row + red flag
- Left-aligned "ribbon" toolbar with icon + label buttons
- Segoe UI font stack, Fluent 2 colours, Outlook-style dark mode

## Install

1. Copy the `outlook` folder into `roundcube/skins/` (Elastic must stay installed).
2. In `config/config.inc.php`:

       $config['skin'] = 'outlook';
       // optional: the text shown in the top bar
       $config['product_name'] = 'Mail';

3. Clear your browser cache. Users can also pick it under Settings > Preferences > User Interface.

## Customising / rebuilding

Colours live in `styles/_variables.less`, component rules in `styles/_outlook.less`.
Rebuild with Node's `lessc` (from inside `skins/outlook`):

    npm install -g less less-plugin-clean-css
    ./build.sh

The build needs `skins/elastic/styles` present, since the skin imports Elastic's source.
Tested against Roundcube 1.6.11.

## Notes

- `templates/includes/layout.html` is a copy of Elastic's with the app bar added.
  If a future Roundcube release changes Elastic's layout.html, re-copy it and re-add
  the `<header id="ol-appbar">` block and its script.
- No Microsoft logos or trademarks are included; the login page keeps your own logo
  (`$config['skin_logo']`) and product name.

License: CC BY-SA 3.0 (same as Elastic, which it extends).

## Troubleshooting

**The top bar shows as a plain link and search box, and the rest looks like stock Elastic:**
the theme's stylesheet isn't being loaded. The skin ships both `styles/styles.css` and
`styles/styles.min.css`; make sure both files were copied. (Some installs have a
`styles.css` in Elastic's folder, and Roundcube serves that one if the theme lacks its own.)
After updating, do a hard refresh in the browser (Ctrl+Shift+R).
