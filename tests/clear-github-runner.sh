#!/usr/bin/env bash
# GitHub's machines come with their own web server, database and Docker. Removes
# them, so the installer starts from a clean Ubuntu. Only for GitHub's machines.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true ]] || { echo "Only for GitHub's machines" >&2; exit 1; }
sudo systemctl stop docker mysql apache2 nginx postgresql 2>/dev/null || true
mapfile -t old < <(dpkg-query -W -f '${db:Status-Abbrev} ${Package}\n' 'docker-*' 'moby-*' containerd.io 'mysql-*' 'apache2*' 'php*' 'nginx*' 'libnginx*' 'nodejs*' 2>/dev/null | awk '$1 == "ii" {print $2}')
if [ "${#old[@]}" -gt 0 ]; then sudo apt-get purge -y -qq "${old[@]}"; fi
sudo rm -rf /var/lib/mysql
