#!/usr/bin/env bash
# Sets up the social and news sites in a real database and runs them.
# Needs php with pdo_mysql and mbstring, and a database that DB_HOST, DB_PORT,
# DB_USER and DB_PASS can create databases in. Use a throwaway one.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
tmp="$(mktemp -d)"; pid=""
trap '[[ -z "$pid" ]] || kill "$pid" 2>/dev/null; rm -rf "$tmp"' EXIT
cp -R apps/social-sites apps/news-outlet "$tmp/"; cd "$tmp/social-sites"

echo "== clean install"
bash run-all.sh setup >/dev/null
bash run-all.sh reset --yes --seed >/dev/null
echo "== with the example scenario"
for a in why fakebook linkup; do cp "$a/data/social-seed.example.json" "$a/data/social-seed.json"; done
bash run-all.sh import >/dev/null
bash run-all.sh import | grep -c '0 inserted, 1 already present' | grep -qx 3
bash run-all.sh reset --yes --seed >/dev/null
bash run-all.sh status | grep -c 'exercise accounts 1' | grep -qx 3
(cd ../news-outlet/things && php setup.php >/dev/null)

try() {  # try <folder> <page that must return JSON>
  (cd "$1" && exec php -S 127.0.0.1:3981 router.php >/dev/null 2>&1) & pid=$!
  curl -fsS --noproxy '*' --retry 20 --retry-delay 1 --retry-connrefused -o /dev/null http://127.0.0.1:3981/
  curl -fsS --noproxy '*' "http://127.0.0.1:3981$2" | python3 -m json.tool >/dev/null
  if [[ -f "$1/data/credentials.csv" ]]; then
    pw="$(sed -n '2p' "$1/data/credentials.csv" | cut -d, -f4)"
    curl -fsS --noproxy '*' -H 'Content-Type: application/json' -d "{\"username\":\"aquaflow.comms\",\"password\":\"$pw\"}" http://127.0.0.1:3981/api/login | grep -q '"aquaflow.comms"'
  fi
  kill "$pid"; wait "$pid" 2>/dev/null || true; pid=""
  echo "ok    $1"
}
for a in why fakebook linkup; do try "$a" "/api/config?platform=$a"; done
try ../news-outlet/things /api/articles
echo "All checks passed."
