#!/usr/bin/env bash
# ripple-net's address changes, with a pretend network, so nothing on this computer changes.
#   bash tests/check-network-change.sh
set -euo pipefail
source_file="$(realpath "$(dirname "${BASH_SOURCE[0]}")/../platform-build/provision/config/bin/ripple-net")"
work="$(mktemp -d)"; trap 'rm -rf "${work:?}"' EXIT
mkdir "$work/bin" "$work/netplan"
export RIPPLE_NETPLAN_DIR="$work/netplan" RIPPLE_NET_TRIAL="$work/trial" CALLS="$work/calls" PATH="$work/bin:$PATH"
fail=0
check() { local what="$1"; shift; if "$@"; then echo "PASS $what"; else echo "FAIL $what"; fail=1; fi; }
no() { ! "$@"; }

for c in systemctl systemd-run netplan sleep; do printf '#!/bin/bash\necho "%s $*" >> "$CALLS"\n' "$c" > "$work/bin/$c"; done
# A network card at .100, a router at .1, and another device at .50
cat > "$work/bin/ip" <<'EOF'
#!/bin/bash
case "$*" in
  *route*) echo "default via 192.168.0.1 dev enp1s0 proto dhcp" ;;
  *) echo "3: docker0    inet 172.17.0.1/16 scope global docker0"; echo "2: enp1s0    inet 192.168.0.100/24 scope global enp1s0" ;;
esac
EOF
printf '#!/bin/bash\n[[ "${!#}" == 192.168.0.50 ]]\n' > "$work/bin/ping"
# The script calls ripple-dns-sync by its full path, which isn't here
net="$work/bin/ripple-net"
sed "s#/usr/local/sbin/ripple-dns-sync#true#" "$source_file" > "$net"
chmod +x "$work"/bin/*

echo "first settings" > "$work/netplan/50-cloud-init.yaml"
is() { [[ "$("$net" info | jq -r "$1")" == "$2" ]]; }
as_before() { [[ "$(ls "$work/netplan")" == 50-cloud-init.yaml && "$(cat "$work/netplan/50-cloud-init.yaml")" == "first settings" ]]; }
undo_comes_first() { [[ "$(grep systemd-run "$CALLS" | head -1)" == *ripple-net-undo*on-active=300*undo ]]; }

check "it finds the network card's address, not Docker's" is .address 192.168.0.100
check "and the router's" is .gateway 192.168.0.1
check "an address someone else uses is refused" no "$net" try static 192.168.0.50/24
check "nonsense is refused" no "$net" try static "1.2.3.4; reboot"
check "which leaves nothing behind" no test -e "$work/trial"

"$net" try static 192.168.0.10/24 192.168.0.1
check "the way back is set before the change" undo_comes_first
check "nothing has changed yet" as_before
check "a second change has to wait" no "$net" try dhcp
"$net" apply static 192.168.0.10/24 192.168.0.1 >/dev/null
check "the address is fixed" grep -q "addresses: \[192.168.0.10/24\]" "$work/netplan/60-ripple.yaml"
check "and says so" is .fixed true
check "with a time when it goes back" no is .trial_ends 0
"$net" undo >/dev/null
check "going back restores the settings exactly" as_before
check "and nothing is waiting" is .trial_ends 0

"$net" try static 192.168.0.10/24
"$net" apply static 192.168.0.10/24 >/dev/null
"$net" keep; "$net" undo
check "a kept address stays, even if the way back runs late" is .fixed true
"$net" try dhcp; "$net" apply dhcp >/dev/null; "$net" keep
check "the router can choose again" is .fixed false
check "with the first settings back" as_before

# A change that the network refuses
printf '#!/bin/bash\n[[ ! -f "$RIPPLE_NETPLAN_DIR/60-ripple.yaml" ]]\n' > "$work/bin/netplan"
"$net" try static 192.168.0.10/24
"$net" apply static 192.168.0.10/24 >/dev/null 2>&1
check "a change that fails is put back at once" as_before
check "and nothing is waiting then either" no test -e "$work/trial"
if [[ $fail -eq 0 ]]; then echo "All passed"; fi
exit "$fail"
