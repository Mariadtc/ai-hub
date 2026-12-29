#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
case "$(uname -s)" in
  Darwin) platform=macos ;;
  Linux) platform=windows ;;
  *) echo "Use macOS or Linux under WSL 2." >&2; exit 1 ;;
esac
revision=31e193d62fabcb0bc711a01bac2bb546d7b72773
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
git init -q
git fetch --depth 1 https://github.com/asheshgoplani/agent-deck.git "$revision"
git checkout -q --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = "$revision"
git apply --check "$root/agent-deck-improvements.patch"
git apply "$root/agent-deck-improvements.patch"
CGO_ENABLED=0 go build -mod=readonly -trimpath -ldflags="-s -w" -o "$tmp/deck" ./cmd/agent-deck
install -m 755 "$tmp/deck" "$root/$platform/bin/agent-deck-local"
