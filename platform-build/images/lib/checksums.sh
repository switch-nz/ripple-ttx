#!/usr/bin/env bash
# SHA256SUMS for everything built in this run's output folder.
set -euo pipefail
cd /out
shopt -s nullglob
files=(ripple-*.iso ripple-*.img.xz ripple-*.ripple-update)
[[ ${#files[@]} -gt 0 ]] || { echo "no images found" >&2; exit 1; }
sha256sum "${files[@]}" > SHA256SUMS
cat SHA256SUMS
