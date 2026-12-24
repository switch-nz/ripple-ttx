#!/usr/bin/env bash
# Installs a PC image on a virtual machine with no internet, starts it, and
# checks RIPPLE has set itself up with its own passwords.
#   sudo bash tests/check-image.sh <image.iso> [folder for the disk and screenshots] [update file]
# With an update file, it also updates that server, first from the image on a USB stick and then from the file.
# Needs qemu-system-x86, qemu-utils and python3, 40 GB of disk, and hardware
# virtualisation (/dev/kvm). Takes about 20 minutes.
set -euo pipefail
iso="$(realpath "${1:?usage: check-image.sh <image.iso> [folder]}")"
work="${2:-/tmp/ripple-image-check}"
update="${3:+$(realpath "$3")}"
[[ $EUID -eq 0 && -e /dev/kvm ]] || { echo "Needs root and /dev/kvm" >&2; exit 2; }
mkdir -p "$work"; cd "$work"
disk="$work/disk.qcow2"; mon="$work/monitor"; vm=""; fail=0
cleanup() {
  if [[ -n "$vm" ]]; then kill "$vm" 2>/dev/null || true; fi
  umount "$work/mnt" 2>/dev/null || true
  qemu-nbd -d /dev/nbd0 >/dev/null 2>&1 || true
}
trap cleanup EXIT
check() { local what="$1"; shift; if "$@"; then echo "PASS $what"; else echo "FAIL $what"; fail=1; fi; }
no() { ! "$@"; }
tell() {  # tell <monitor command>
  python3 -c 'import socket,sys,time
s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); time.sleep(.3); s.sendall((sys.argv[2]+"\n").encode()); time.sleep(1)' "$mon" "$1" 2>/dev/null || true
}
start() {  # restrict=on: the machine can't reach anything, but we can reach it
  qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 4096 -no-reboot -display none -vga std \
    -drive "file=$disk,if=virtio,cache=unsafe" -monitor "unix:$mon,server,nowait" \
    -netdev user,id=net,restrict=on,hostfwd=tcp:127.0.0.1:8880-:80 -device virtio-net,netdev=net "$@" &
  vm=$!
}
wait_off() {  # wait_off <seconds> <what>
  local end=$((SECONDS + $1))
  while kill -0 "$vm" 2>/dev/null; do
    if (( SECONDS > end )); then tell "screendump $work/stuck.ppm"; echo "FAIL $2 took too long"; exit 1; fi
    sleep 5
  done
  wait "$vm" || true; vm=""
}
code() { curl -s --noproxy '*' -m 10 -o /dev/null -w '%{http_code}' -H "Host: $1" "http://127.0.0.1:8880$2" || true; }
loads() { [[ "$(code "$1" "$2")" =~ ^(200|302)$ ]]; }

rm -f "$disk"; qemu-img create -q -f qcow2 "$disk" 30G
echo "== install (nothing happens until a key is pressed, so press Enter)"
start -cdrom "$iso" -boot d
sleep 25; tell "sendkey ret"
wait_off 2400 "the install"
echo "    finished after $((SECONDS / 60)) minutes"

echo "== first start"
start
end=$((SECONDS + 2400))
# The control panel is the last component to be installed
until loads ripple.rpl /control/; do
  if (( SECONDS > end )) || ! kill -0 "$vm" 2>/dev/null; then tell "screendump $work/stuck.ppm"; echo "FAIL RIPPLE didn't set itself up"; fail=1; break; fi
  sleep 10
done
sleep 45   # the firewall and clean-up steps
for site in "ripple.rpl /audience" "mail.rpl /" "ctf.rpl /login" "why.rpl /" "fakebook.rpl /" "linkup.rpl /" "things.rpl /" "viruspartial.rpl /" "cyberchef.rpl /"; do
  # shellcheck disable=SC2086
  check "http://${site/ /}" loads $site
done
check "the wizard's address works without DNS" loads 10.0.2.15 /control/
check "CTFd can't be claimed" test "$(code ctf.rpl /setup)" = 302
tell "screendump $work/ready.ppm"
tell system_powerdown
wait_off 240 "shutting down"

echo "== what it left on the disk"
modprobe nbd max_part=8; qemu-nbd -r -c /dev/nbd0 "$disk"; sleep 3; mkdir -p mnt
root="$(lsblk -nrbo NAME,SIZE,TYPE /dev/nbd0 | awk '$3 == "part"' | sort -k2 -n | tail -1 | cut -d' ' -f1)"
mount -o ro,noload "/dev/$root" mnt
check "set-up finished" test -f mnt/var/lib/ripple/.provisioned
if [[ ! -f mnt/var/lib/ripple/.provisioned ]]; then tail -60 mnt/var/log/ripple-firstboot.log || true; fi
is_password() { perl -e 'my ($pw, $hash) = @ARGV; exit(crypt($pw, $hash) eq $hash ? 0 : 1)' "$1" "$(sed -n 's/^ripple:\([^:]*\):.*/\1/p' mnt/etc/shadow)"; }
shown="$(sed -n 's/.*sign-in:.*password:  *//p' mnt/etc/issue.d/ripple-password.issue || true)"
check "the published password no longer works" no is_password ripple
check "the password on the screen works" is_password "${shown:-none}"
setup="$(sed -n 's/.*\/control\/ .*password:  *//p' mnt/etc/issue.d/ripple-setup.issue || true)"
opens_panel() {
  python3 - "$1" mnt/var/lib/ripple/control-panel/config.json <<'PY'
import hashlib, json, sys
c = json.load(open(sys.argv[2]))
_, rounds, salt, stored = c["admin_password_hash"].split("$")
sys.exit(c["setup_done"] or hashlib.pbkdf2_hmac("sha256", sys.argv[1].encode(), salt.encode(), int(rounds)).hex() != stored)
PY
}
check "the screen shows how to open the wizard, with the right password" opens_panel "${setup:-none}"
umount mnt; qemu-nbd -d /dev/nbd0 >/dev/null

echo "== choosing an exercise, still with no internet"
start -device qemu-xhci -drive "if=none,id=stick,format=raw,readonly=on,file=$iso" -device usb-storage,drive=stick
end=$((SECONDS + 600))
until loads ripple.rpl /control/ || (( SECONDS > end )); do sleep 5; done
choose() {  # an exercise's websites are made when it's chosen
  python3 - "${setup:-none}" <<'PY'
import http.cookiejar, json, sys, time, urllib.request
web = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def panel(path, body=None):
    headers = {"Host": "ripple.rpl", "Content-Type": "application/json", "X-Ripple": "1"}
    return json.load(web.open(urllib.request.Request("http://127.0.0.1:8880/control/api/" + path, body and json.dumps(body).encode(), headers), timeout=120))
panel("login", {"username": "ripple", "password": sys.argv[1]})
panel("exercise/select", {"id": "water-ot-dosing"})
for _ in range(100):
    setup = panel("status")["team_setup"]
    if setup["status"] != "working":
        break
    time.sleep(3)
print("   ", setup)
sys.exit(setup["status"] != "ready")
PY
}
check "its websites are made" choose
check "http://aquaflow-water.rpl loads" loads aquaflow-water.rpl /

care() {  # care stick | care <update file>   as a facilitator does it, in the control panel
  python3 - "${setup:-none}" "$1" <<'PY'
import http.cookiejar, json, os, sys, time, urllib.request
def panel(path, body=None, file=None):
    headers = {"Host": "ripple.rpl", "Content-Type": "application/json", "X-Ripple": "1"}
    if file:
        headers["Content-Length"] = str(os.path.getsize(file))
    data = open(file, "rb") if file else body and json.dumps(body).encode()
    return json.load(web.open(urllib.request.Request("http://127.0.0.1:8880/control/api/" + path, data, headers), timeout=600))
def sign_in():
    global web
    web = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    panel("login", {"username": "ripple", "password": sys.argv[1]})
sign_in()
if sys.argv[2] == "stick":
    sticks = panel("care", {"do": "look"})["sticks"]
    print("   ", sticks)
    found = next(i for s in sticks for i in s["items"] if i["kind"] == "update")
else:
    found = panel("care/upload?name=" + os.path.basename(sys.argv[2]), file=sys.argv[2])
    print("   ", found)
if found["problem"]:
    sys.exit(1)
panel("care", {"do": "update", "file": found["file"]})
began, seen = time.time(), []
while time.time() - began < 1500:
    time.sleep(3)
    try:
        s = panel("session")
    except (OSError, ValueError):
        continue
    if not s["care"]:
        break
    if s["care"]["step"] not in seen:
        seen.append(s["care"]["step"])
sign_in()
end = panel("status")
print("   ", seen, end["care"], f"{time.time() - began:.0f} seconds")
sys.exit(end["care"]["state"] != "done" or end["exercise"]["id"] != "water-ot-dosing")
PY
}
if [[ -n "$update" ]]; then
  echo "== updating it, still with no internet"
  check "from the installer on a USB stick" care stick
  check "from the small update file" care "$update"
  check "http://aquaflow-water.rpl still loads" loads aquaflow-water.rpl /
  check "so does the CTF" loads ctf.rpl /login
fi
tell system_powerdown
wait_off 240 "shutting down again"
exit "$fail"
