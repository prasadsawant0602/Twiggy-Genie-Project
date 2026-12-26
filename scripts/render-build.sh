#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python -m pip install -r backend/requirements.txt
python -m pip check

# Native Python services need Node only while building the static assets.
version=v22.24.0
if [[ "$(node --version 2>/dev/null || true)" != "$version" ]] || ! command -v npm >/dev/null; then
  [[ "$(uname -sm)" == 'Linux x86_64' ]] || { echo "Install Node $version for this platform"; exit 1; }
  tmp="$(mktemp -d)"
  trap 'rm -rf -- "$tmp"' EXIT
  archive="node-$version-linux-x64.tar.xz"
  curl --fail --silent --show-error --location --retry 3 \
    "https://nodejs.org/dist/$version/$archive" -o "$tmp/$archive"
  echo "d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2  $tmp/$archive" | sha256sum --check -
  tar -xJf "$tmp/$archive" -C "$tmp"
  export PATH="$tmp/node-$version-linux-x64/bin:$PATH"
fi
cd frontend
npm ci --include=dev --legacy-peer-deps --no-audit
npm run build
test -s dist/index.html
