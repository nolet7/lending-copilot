#!/usr/bin/env bash
# Zip each skill for upload to Claude (one zip per skill, folder at the top level).
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf dist/skills && mkdir -p dist/skills
for d in skills/*/; do n=$(basename "$d"); (cd skills && zip -qr "../dist/skills/$n.zip" "$n"); echo "dist/skills/$n.zip"; done
