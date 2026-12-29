#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
root="$PWD"
link="$HOME/.local/bin/hub"
if [[ $(uname -s) != Darwin ]]; then echo "Use macOS." >&2; exit 1; fi
if [[ -e "$link" || -L "$link" ]]; then
    if [[ ! -L "$link" || $(readlink "$link") != "$root/bin/hub" ]]; then
        echo "Existing hub preserved. Resolve the name conflict at $link first." >&2
        exit 1
    fi
fi
test -x /usr/bin/python3
test -x /opt/homebrew/bin/tmux || { echo "Install tmux in /opt/homebrew/bin first." >&2; exit 1; }
if [[ ! -x bin/agent-deck-local ]]; then bash ../build-deck.sh; fi
mkdir -p "$HOME/.local/bin" workspace .runtime
/usr/bin/python3 bin/configure.py "$root"
if ! bin/deck list --json >/dev/null 2>&1; then
    bin/deck profile create ai-hub
fi
if [[ ! -L "$link" ]]; then ln -s "$root/bin/hub" "$link"; fi
bin/hub --check
