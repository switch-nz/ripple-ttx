# Gmail-style skin for Roundcube

A Gmail-inspired (Material 3) theme for Roundcube 1.6, built as a child skin of
Elastic, so Elastic's features, plugins, dark mode and mobile layout keep working.

What it changes:

- Top bar on a pale blue-grey canvas: menu button, product name, large rounded
  search box (moved out of the message list), settings and an initial avatar
- Left rail (Mail / Contacts / Settings) with pill-shaped selection, like Gmail's app rail
- Big pastel "Compose" button at the top of the folder pane
- Folder list with rounded "pill" selection and bold unread counts
- Menu button collapses the folder pane (remembered per browser); Compose then
  becomes a square button in the rail
- Message list and reading pane sit together on one rounded white panel
- Message rows: star on the left, sender + date, subject below; unread rows white
  and bold, read rows tinted; hover lift shadow; stars replace flags
- Round icon-only toolbar buttons, blue rounded "Send" button, borderless compose fields
- Notifications pop up at the bottom left, Material-style dialogs, Gmail-like dark mode

## Install

1. Copy the `gmail` folder into `roundcube/skins/` (Elastic must stay installed).
2. In `config/config.inc.php`:

       $config['skin'] = 'gmail';
       $config['product_name'] = 'Mail';   // text shown next to the logo mark

3. Users can also choose it under Settings > Preferences > User Interface.

## Customising / rebuilding

Colours are in `styles/_variables.less`; layout and component rules are in `styles/_gmail.less`.

    npm install -g less less-plugin-clean-css
    ./build.sh

The build imports `skins/elastic/styles`, so Elastic must be present. Tested on Roundcube 1.6.11.

## Notes

- `templates/includes/layout.html` is Elastic's copy with the top bar added. If a future
  Roundcube release changes Elastic's layout.html, re-copy it and re-add the
  `<header id="gm-appbar">` block and its script.
- The font stack prefers Google Sans if it is installed on the user's machine and
  falls back to Roboto (bundled with Elastic), so it works fully offline.
- No Google logos or trademarks are included; the login page keeps your own logo
  (`$config['skin_logo']`) and product name.

License: CC BY-SA 3.0 (same as Elastic, which it extends).

## Troubleshooting

**The top bar shows as a plain link and search box, and the rest looks like stock Elastic:**
the theme's stylesheet isn't being loaded. The skin ships both `styles/styles.css` and
`styles/styles.min.css`; make sure both files were copied. (Some installs have a
`styles.css` in Elastic's folder, and Roundcube serves that one if the theme lacks its own.)
After updating, do a hard refresh in the browser (Ctrl+Shift+R).
