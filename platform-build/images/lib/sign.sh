#!/usr/bin/env bash
# List every file of a new version with its checksum, and sign the list, so that a server can tell that an
# update is genuine and complete. ripple-care checks both before it changes anything.
#   sign.sh <ripple folder>
# The private key is in RIPPLE_SIGNING_KEY, as PEM. Without one the version isn't signed: only servers that have
# never had a signed version take it as an update. How to make a key: images/README.md.
set -euo pipefail
cd "${1:?ripple folder}"
known=provision/config/update-key.pem   # goes on the server, and may be in the repository
rm -f SHA256SUMS SHA256SUMS.sig
if [[ -n "${RIPPLE_SIGNING_KEY:-}" ]]; then
  key="$(mktemp)"; trap 'rm -f "$key" "$key.sig"' EXIT   # mktemp made it readable by this user only
  printf '%s\n' "$RIPPLE_SIGNING_KEY" > "$key"
  public="$(openssl pkey -in "$key" -passin pass: -pubout 2>/dev/null)" || {
    echo "RIPPLE_SIGNING_KEY isn't a private key. See Signing updates in images/README.md" >&2; exit 1; }
  if [[ -f "$known" && "$(openssl pkey -pubin -in "$known" -pubout)" != "$public" ]]; then
    echo "RIPPLE_SIGNING_KEY isn't the private half of provision/config/update-key.pem, so servers would refuse this version" >&2; exit 1
  fi
  printf '%s\n' "$public" > "$known"
fi

odd="$(find . -path ./nocloud -prune -o ! -type f ! -type d -print -o -name $'*[\n\\\\]*' -print)"
[[ -z "$odd" ]] || { echo "Only plain files can be in a version, and not: $odd" >&2; exit 1; }
# nocloud is for a new installation, so an update leaves it out
list="$(find . -path ./nocloud -prune -o -type f -printf '%P\0' | LC_ALL=C sort -z | xargs -0 sha256sum)"
printf '%s\n' "$list" > SHA256SUMS

if [[ -n "${key:-}" ]]; then
  openssl dgst -sha256 -sign "$key" -out "$key.sig" SHA256SUMS
  openssl base64 -A -in "$key.sig" -out SHA256SUMS.sig
  echo "    signed: $(wc -l < SHA256SUMS) files"
else
  echo "    NOT SIGNED: there is no RIPPLE_SIGNING_KEY"
fi
