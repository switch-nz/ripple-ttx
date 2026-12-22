#!/usr/bin/env bash
# Copy the current app code from ../apps into the slots the installer reads.
# Run this before images/build.sh, packer build or provision/install.sh.
# Edit code in apps/ only: everything it copies here is replaced on each run.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPS="$(dirname "$HERE")/apps"
FILES="$HERE/provision/files"

load() {  # load <source folder> <slot>
  [[ -d "$APPS/$1" ]] || { echo "MISSING apps/$1" >&2; exit 1; }
  rm -rf "${FILES:?}/$2"
  mkdir -p "$FILES/$2"
  cp -R "$APPS/$1/." "$FILES/$2/"
  # Never ship local state or dependencies into an image
  rm -rf "$FILES/$2/node_modules" "$FILES/$2/.git"
  echo "loaded  apps/$1  ->  provision/files/$2"
}

load presentation/app slidesynq
rm -rf "$FILES/slidesynq/data" "$FILES/slidesynq/config.json"
load control-panel/src control-panel
for a in why fakebook linkup; do load "social-sites/$a" "social/$a"; done
load news-outlet/things social/things
load viruspartial/site viruspartial
load ctf/theme  ctfd/theme
load ctf/plugin ctfd/plugin
for s in gmail outlook; do load "webmail/skins/$s" "roundcube-skins/$s"; done

echo
echo "NOT loaded yet (see each app's BRIEF.md):"
echo "  ot-simulator             code still to be recovered"
echo "  webmail/plugins          installer has no step for Roundcube plugins"
echo "  wordpress-sites          no generic themes or content yet"
