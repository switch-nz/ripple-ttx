#!/usr/bin/env bash
# Checks that need no server: scripts, settings, app code, and that nothing
# private is about to be published. Needs shellcheck, php and python3-yaml.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
PB=platform-build; fail=0
ok()  { echo "ok    $*"; }
bad() { echo "FAIL  $*"; fail=1; }
check() { local what="$1"; shift; local out; if out="$("$@" 2>&1)"; then ok "$what"; else bad "$what"; echo "$out" | sed 's/^/      /'; fi; }
lines() { grep -Ev '^\s*(#|$)' "$1"; }

# Scripts
mapfile -t scripts < <(find "$PB" tests apps -name '*.sh' -not -path '*/node_modules/*' -not -name ripple-skins.sh; find "$PB/provision/config/bin" -type f)
shell_only=(); for s in "${scripts[@]}"; do head -1 "$s" | grep -q python || shell_only+=("$s"); done; scripts=("${shell_only[@]}")
check "ShellCheck (${#scripts[@]} scripts)" shellcheck -x -S warning "${scripts[@]}"
for s in "${scripts[@]}"; do [[ -x "$s" || "$s" == */lib/* ]] || bad "$s is not executable"; done

# Settings
check "install templates are valid YAML" python3 - <<'PY'
import glob, yaml
for p in glob.glob('platform-build/images/lib/target/*.in') + ['platform-build/packer/http/user-data.pkrtpl']:
    yaml.safe_load(open(p).read().replace('${', '{'))
PY
C="$PB/provision/config"
[[ -z "$(lines $C/sites.list | grep -Ev '^[a-z0-9.-]+\.[a-z]+\|.+$')" ]] && ok sites.list || bad "sites.list: each line is domain|Title or domain|Title|content folder"
[[ -z "$(lines $C/sites.list | grep -E '^(ripple|mail|webmail|team|teams|ctf|cyberchef|why|fakebook|linkup|things|viruspartial)\.')" ]] && ok "sites.list uses no reserved name" || bad "sites.list uses a name that belongs to another app"
[[ -z "$(lines $C/mail-users.list | grep -Ev '^[^|@ ]+@[^|@ ]+\|[^|]+\|')" ]] && ok mail-users.list || bad "mail-users.list: each line is email|password|Name"
[[ -z "$(lines $C/shares.list | grep -Ev '^[A-Za-z0-9_-]+\|/[^|]+\|(ro|rw)\|')" ]] && ok shares.list || bad "shares.list: each line is name|path|ro or rw|comment"

check "every download has a fixed version and a checksum" python3 - <<'PY'
import pathlib, re, sys
bad = []
env = dict(x.split('=', 1) for x in pathlib.Path('platform-build/images/defaults.env').read_text().splitlines() if re.match(r'[A-Z]\w*=', x))
bad += [f'{k} has no checksum' for k, v in env.items() if k.endswith('_IMAGE') and not re.search(r':[^@]+@sha256:[0-9a-f]{64}$', v)]
bad += [f'{k} is not a checksum' for k, v in env.items() if k.endswith('_SHA256') and not re.fullmatch(r'[0-9a-f]{64}', v)]
for p in pathlib.Path('platform-build').rglob('*.sh'):
    for m in re.finditer(r'^\s*fetch (?:[^\n]*\\\n)*[^\n]*', p.read_text(), re.M):
        if not re.search(r'_SHA256\b|"\$sum"', m[0]):
            bad.append(f'{p}: no checksum: {m[0].strip()}')
for p in pathlib.Path('.github/workflows').glob('*.yml'):
    bad += [f'{p}: name the exact commit: {u}' for u in re.findall(r'uses: (\S+)', p.read_text()) if not u.startswith('./') and not re.search(r'@[0-9a-f]{40}$', u)]
print('\n'.join(bad)); sys.exit(bool(bad))
PY
check "only genuine updates are accepted" python3 tests/check-update-signing.py

# App code
mapfile -t php < <(find apps "$PB" -name '*.php' -not -path '*/node_modules/*'; find apps -name ripple-skins.sh)
bad_php=(); for f in "${php[@]}"; do php -l "$f" >/dev/null 2>&1 || bad_php+=("$f"); done
[[ ${#bad_php[@]} -eq 0 ]] && ok "PHP syntax (${#php[@]} files)" || bad "PHP syntax: ${bad_php[*]}"
check "Python syntax" python3 -c "
import ast, pathlib
for p in [*pathlib.Path('apps').rglob('*.py')]: ast.parse(p.read_text(encoding='utf-8'), str(p))"
check "VirusPartial results" python3 apps/viruspartial/tools/make-result.py --check
check "exercise packs name files that exist" python3 - <<'PY'
import json, pathlib, sys
bad = []
for p in pathlib.Path('apps/control-panel/src/exercises').glob('*/exercise.json'):
    for i in json.loads(p.read_text(encoding='utf-8'))['injects']:
        refs = list(i.get('attachments') or []) + [d['file'] if isinstance(d, dict) else d for d in i.get('drop') or []] + [w['page'] for w in i.get('web') or [] if w.get('page')]
        bad += [f"{p}: {i['id']} needs {r}" for r in refs if not (p.parent / r).is_file()]
print('\n'.join(bad)); sys.exit(bool(bad))
PY

check "a network address change that isn't kept is put back" bash tests/check-network-change.sh
check "exercise packs run from start to finish" python3 apps/control-panel/tests/exercise_packs.py
check "two teams run exercises side by side" python3 apps/control-panel/tests/teams.py
check "the organisations' websites are complete" python3 tests/check-websites.py

check "the social sites know the organisations by the names on their websites" python3 - <<'PY'
import json, pathlib, sys
sites = {p.parent.name.replace('-', '_'): json.loads(p.read_text(encoding='utf-8'))['title'] for p in pathlib.Path('apps/wordpress-sites').rglob('site.json')}
bad = []
for app in ('why', 'fakebook', 'linkup'):
    for handle, o in json.loads(pathlib.Path(f'apps/social-sites/{app}/data/world.json').read_text(encoding='utf-8'))['organisations'].items():
        if sites.get(handle) != o['name']:
            bad.append(f"{app}: {handle} is {o['name']!r}, and its website is {sites.get(handle)!r}")
print('\n'.join(bad)); sys.exit(bool(bad))
PY

# The installer gets every app (run on a copy, so this folder isn't changed)
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/r"; cp -R apps "$PB" "$tmp/r/"
check "load-apps.sh" bash "$tmp/r/$PB/load-apps.sh"
for f in slidesynq/package.json control-panel/start.sh social/why/api.php social/fakebook/api.php social/linkup/api.php social/things/api.php social/why/publish.php social/linkup/data/world.json social/things/reset-exercise.php \
         viruspartial/index.html wordpress/seed.php wordpress/ripple-guard.php wordpress/theme/functions.php wordpress/content/aquaflow-water/site.json ctfd/theme/ripple/static ctfd/plugin/ripple/__init__.py roundcube-skins/outlook/meta.json roundcube-skins/gmail/meta.json; do
  [[ -e "$tmp/r/$PB/provision/files/$f" ]] || bad "the installer wouldn't get $f"
done

# Safe to publish
priv="$(find apps "$PB" exercises \( -name social-seed.json -o -name credentials.csv -o -name credentials.txt -o -name ripple.env -o -name state.json \) -not -path '*/node_modules/*')"
[[ -z "$priv" ]] && ok "no private exercise data or logins" || bad "private files present: $priv"
ext="$(grep -rnoE '(src|href)="https?://[^"]+"|@import[^;]*https?://[^;]+|url\(["'"'"']?https?://' apps/viruspartial/site apps/presentation/app/public apps/social-sites apps/news-outlet apps/control-panel/src --include='*.html' --include='*.css' | grep -vE '\$\{|\.rpl' | grep -E 'src=|@import|url\(|stylesheet' || true)"
[[ -z "$ext" ]] && ok "app pages load nothing from the internet" || { bad "loaded from the internet:"; echo "$ext"; }

echo; [[ $fail -eq 0 ]] && echo "All checks passed." || echo "Some checks failed."
exit $fail
