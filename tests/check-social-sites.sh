#!/usr/bin/env bash
# Sets up the social and news sites in a real database and runs them.
# Needs php with pdo_mysql and mbstring, and a database that DB_HOST, DB_PORT,
# DB_USER and DB_PASS can create databases in. Use a throwaway one.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
tmp="$(mktemp -d)"; pid=""
ACCOUNTS="$PWD/platform-build/provision/config/lib/social-account.php"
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

same() {  # same <what it is> <what it should be> <what it was>
  if [[ "$2" == "$3" ]]; then echo "ok    $1"; else echo "FAIL  $1: expected '$2', got '$3'"; exit 1; fi
}
ask() {  # ask <site> <SQL>  prints the answer, one line for each row
  php -r '$p = new PDO("mysql:host=" . getenv("DB_HOST") . ";port=" . (getenv("DB_PORT") ?: 3306) . ";dbname=$argv[1]_db;charset=utf8mb4", getenv("DB_USER"), getenv("DB_PASS"));
    foreach ($p->query($argv[2]) as $r) { echo implode("|", array_filter($r, "is_int", ARRAY_FILTER_USE_KEY)), "\n"; }' "$1" "$2"
}
everything() { ask "$1" "SELECT u.username, p.content, r.content FROM users u LEFT JOIN posts p ON p.user_id = u.id LEFT JOIN posts r ON r.id = p.reply_to ORDER BY 1, 2, 3" | sha256sum; }

echo "== what's there before an exercise"
for f in world.php publish.php lib.php api.php common.js; do
  same "$f is the same on every site" 1 "$(sha256sum why/$f fakebook/$f linkup/$f | cut -d' ' -f1 | sort -u | wc -l)"
done
for a in why fakebook linkup; do
  same "$a: every default account has posted" "" "$(ask $a "SELECT username FROM users u WHERE is_admin = 0 AND email = '' AND NOT EXISTS (SELECT 1 FROM posts WHERE user_id = u.id)")"
  same "$a: every written reply is there" "$(php -r '$n = 0; $w = json_decode(file_get_contents($argv[1]), true)["people"]; array_walk_recursive($w, function ($v, $k) use (&$n) { $n += $k === "from"; }); echo $n;' $a/data/world.json)" \
    "$(ask $a "SELECT COUNT(*) FROM posts WHERE reply_to IS NOT NULL AND starter = 1")"
  same "$a: nothing is posted in the future" 0 "$(ask $a "SELECT COUNT(*) FROM posts WHERE created_at > UNIX_TIMESTAMP()")"
done

echo "== an exercise posts, and the reset puts it all back"
for a in why fakebook linkup; do
  before="$(everything $a)"
  for _ in 1 2; do echo '{"posts": [{"name": "Nell Baxter", "text": "Brown water!", "likes": 12}, {"name": "Zo\u00eb From Nowhere", "text": "Mine too"}]}' | (cd $a && php publish.php >/dev/null); done
  same "$a: posted once each, newest first" "Brown water!|12
Mine too|0" "$(ask $a "SELECT content, baseline_likes FROM posts WHERE starter = 0 AND created_at > UNIX_TIMESTAMP() - 300 ORDER BY content")"
  ask $a "UPDATE posts SET created_at = created_at - 900000 WHERE starter = 1" 2>/dev/null || true
  (cd $a && php publish.php refresh)
  same "$a: old default posts look recent again" 1 "$(ask $a "SELECT MAX(created_at) > UNIX_TIMESTAMP() - 3700 FROM posts WHERE starter = 1")"
  (cd $a && php reset-exercise.php --yes --seed >/dev/null)
  same "$a: the reset put everything back" "$before" "$(everything $a)"
done
if echo "{\"posts\": [{\"name\": \"Nell Baxter\", \"text\": \"$(printf 'x%.0s' {1..281})\"}]}" | (cd why && php publish.php >/dev/null 2>&1); then echo "FAIL  a post that's too long was accepted"; exit 1; fi
cd ../news-outlet/things
stories() { ask things "SELECT title, body, byline, starter FROM articles ORDER BY title" | sha256sum; }
before="$(stories)"; admin="$(ask things "SELECT pw_hash FROM admins")"
for _ in 1 2; do echo '{"news": [{"title": "Water turns brown", "category": "National", "summary": "s", "body": "One.\n\nTwo."}]}' | php publish.php >/dev/null; done
same "things: the new story leads, once" "Water turns brown" "$(ask things "SELECT title FROM articles WHERE starter = 0 OR id = (SELECT id FROM articles ORDER BY created_at DESC LIMIT 1)")"
php reset-exercise.php --yes >/dev/null
same "things: the reset put everything back" "$before" "$(stories)"
same "things: the administrator's password stays" "$admin" "$(ask things "SELECT pw_hash FROM admins")"
cd ../../social-sites

echo "== the exercise's organisations"
accounts() {  # accounts <site> <accounts to remove> <other organisations> <team>...
  local site="$1" gone="$2" others="$3" t list=""; shift 3
  for t in "$@"; do list+="${list:+,}{\"username\":\"aquaflow_water${t:+_$t}\",\"organisation\":\"aquaflow_water\",\"name\":\"AquaFlow Water Services${t:+ ($t)}\",\"about\":\"\",\"website\":\"\",\"password\":\"pw-$t\"}"; done
  echo "{\"accounts\":[$list],\"others\":[$others],\"remove\":[$gone],\"db_user\":\"$DB_USER\",\"db_pass\":\"$DB_PASS\",\"demo_pass\":\"demo\"}" | php "$ACCOUNTS" "$PWD/$site"
}
who() { ask "$1" "SELECT username, COUNT(DISTINCT p.id) > 0 FROM users u LEFT JOIN posts p ON p.user_id = u.id WHERE username REGEXP '^(aquaflow_|northgrid|portwick_council)' GROUP BY username ORDER BY username"; }
for a in why fakebook linkup; do
  before="$(everything $a)"
  same "$a: no organisations until an exercise needs them" "" "$(who $a)"
  accounts $a "" '"portwick_council","not_a_known_site"' ""
  same "$a: the exercise's organisations have accounts with posts" "aquaflow_water|1
portwick_council|1" "$(who $a)"
  accounts $a '"aquaflow_water"' "" blue red
  same "$a: each team has its own, and the ones not needed are gone" "aquaflow_water_blue|1
aquaflow_water_red|1" "$(who $a)"
  same "$a: teams don't repeat each other's posts" 0 "$(ask $a "SELECT COUNT(*) FROM posts p JOIN posts q ON q.content = p.content AND q.id > p.id WHERE p.starter = 1 AND q.starter = 1 AND p.reply_to IS NULL")"
  accounts $a '"aquaflow_water_blue","aquaflow_water_red"' '"northgrid_energy"'
  same "$a: another exercise has other organisations" "northgrid_energy|1" "$(who $a)"
  accounts $a "" ""
  same "$a: with none, everything is as it was" "$before" "$(everything $a)"
done
echo "All checks passed."
