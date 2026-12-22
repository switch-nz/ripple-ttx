#!/bin/sh
# Rebuild this skin's CSS from its LESS sources (needs: npm i -g less less-plugin-clean-css)
set -e
cd "$(dirname "$0")"
lessc --rewrite-urls=all --clean-css="--s1 --advanced" styles/styles.less > styles/styles.min.css
# Also publish as styles.css: Roundcube looks for styles.css first, and on installs whose
# Elastic folder contains a styles.css it would otherwise serve Elastic's stylesheet instead.
cp styles/styles.min.css styles/styles.css
echo built
