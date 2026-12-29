#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ ${1:-} == --dry-run ]]; then
    /usr/bin/python3 -B -m unittest discover -s tests
    exit
fi
if [[ $(uname -m) != x86_64 ]] || ! grep -qi microsoft /proc/sys/kernel/osrelease; then
    echo 'Open this installer in Ubuntu x64 under WSL 2.' >&2
    exit 1
fi
if (( EUID == 0 )); then echo 'Run as your regular Ubuntu user.' >&2; exit 1; fi

root="$HOME/.local/share/ai-hub"
launcher="$HOME/.local/bin/hub"
if [[ -e "$launcher" || -L "$launcher" ]]; then
    if [[ ! -L "$launcher" || $(readlink "$launcher") != "$root/bin/hub" ]]; then
        echo "Existing hub command preserved at $launcher. Resolve the name conflict first." >&2
        exit 1
    fi
fi
if [[ -e "$root" && ! -f "$root/.wsl-hub" ]]; then
    echo "Unrecognized directory preserved at $root" >&2
    exit 1
fi
if ! command -v tmux >/dev/null || ! command -v less >/dev/null || ! test -x /usr/bin/python3; then
    echo 'Ubuntu needs tmux, less and python3. Installing missing system packages.'
    sudo apt-get update
    sudo apt-get install -y tmux less python3
fi
if [[ ! -x bin/agent-deck-local ]]; then bash ../build-deck.sh; fi
mkdir -p "$HOME/.local/bin" "$root"/{bin/providers,roles,workspace,.runtime}
touch "$root/.wsl-hub"
install -m 755 bin/{hub,deck} "$root/bin/"
install -m 755 bin/agent-deck-local "$root/bin/agent-deck-local.new"
mv -f "$root/bin/agent-deck-local.new" "$root/bin/agent-deck-local"
install -m 755 bin/providers/{codex,claude} "$root/bin/providers/"
install -m 644 bin/*.py "$root/bin/"
install -m 644 roles/*.md "$root/roles/"
install -m 644 TERMINAL.md ../LICENSE-Agent-Deck.txt README.md "$root/"
export PATH="$HOME/.local/bin:$PATH"
/usr/bin/python3 "$root/bin/configure.py" "$root"
if ! "$root/bin/deck" list --json >/dev/null 2>&1; then
    "$root/bin/deck" profile create ai-hub || "$root/bin/deck" list --json >/dev/null
fi
if [[ ! -L "$launcher" ]]; then ln -s "$root/bin/hub" "$launcher"; fi
echo 'AI Hub installed. Reopen Ubuntu and run hub --check. Start with hub or Start-Hub.cmd.'
echo 'Install and sign into codex and agy inside Ubuntu for Work Chat. See README.md.'
