#!/usr/bin/env bash
# Drive all three social platforms at once.
#
#   ./run-all.sh setup              create databases + schema + demo content
#   ./run-all.sh import             import the exercise accounts, profiles, posts
#   ./run-all.sh reset --yes --seed wipe a run and restore the pre-incident state
#   ./run-all.sh status             show account/post counts per platform
#
# Administrator accounts are never created, modified or deleted by reset.
#
# PLATFORM_ROOT defaults to the directory holding this script. Set it if the
# three apps live elsewhere:
#   PLATFORM_ROOT=/var/www/social ./run-all.sh import

set -uo pipefail

ROOT="${PLATFORM_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
PLATFORMS=(why fakebook linkup)
PHP="${PHP_BIN:-php}"

cmd="${1:-}"
shift || true

if [[ -z "$cmd" ]]; then
    sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 1
fi

fail=0
for p in "${PLATFORMS[@]}"; do
    dir="$ROOT/$p"
    if [[ ! -d "$dir" ]]; then
        echo "!! $p — not found at $dir (skipping)"
        fail=1
        continue
    fi
    echo
    echo "=============================================================="
    echo "  $p"
    echo "=============================================================="
    case "$cmd" in
        setup)
            ( cd "$dir" && "$PHP" setup.php "$@" ) || fail=1
            ;;
        import)
            ( cd "$dir" && "$PHP" import-exercise.php "$@" ) || fail=1
            ;;
        reset)
            ( cd "$dir" && "$PHP" reset-exercise.php "$@" ) || fail=1
            ;;
        status)
            ( cd "$dir" && "$PHP" -r '
                require "config.php"; require "lib.php";
                $pdo = db();
                $u = $pdo->query("SELECT COUNT(*) c FROM users")->fetch()["c"];
                $a = $pdo->query("SELECT COUNT(*) c FROM users WHERE is_admin=1")->fetch()["c"];
                $p = $pdo->query("SELECT COUNT(*) c FROM posts WHERE reply_to IS NULL")->fetch()["c"];
                $r = $pdo->query("SELECT COUNT(*) c FROM posts WHERE reply_to IS NOT NULL")->fetch()["c"];
                $m = $pdo->query("SELECT COUNT(*) c FROM users WHERE email <> \"\"")->fetch()["c"];
                echo "  users: $u (admins $a, exercise accounts $m)\n";
                echo "  posts: $p  replies: $r\n";
                if (PLATFORM_EDGE === "connect") {
                    $c = $pdo->query("SELECT COUNT(*) c FROM companies")->fetch()["c"];
                    echo "  company pages: $c\n";
                }
            ' ) || fail=1
            ;;
        *)
            echo "Unknown command: $cmd" >&2
            exit 1
            ;;
    esac
done

echo
if [[ $fail -eq 0 ]]; then
    echo "All platforms: $cmd complete."
else
    echo "Finished with errors — see output above." >&2
fi
exit $fail
