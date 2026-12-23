# WordPress exercise sites

Ordinary-looking websites that can be defaced or taken offline during an exercise.

**Plugs in:** `platform-build/provision/scripts/20-wordpress.sh` creates one site per line in `provision/config/sites.list`,
in `/var/www/html/<site>`. It sets up a fictional water company, power company, hospital, retailer, council, port and airport. The sites start empty: no theme
or content is applied, and there are none here yet.

## What's left
1. Make a generic theme and starter content for each sector.
2. Add an installer step that applies a theme and content to a site.
3. Write a reset script that never touches administrator accounts.
