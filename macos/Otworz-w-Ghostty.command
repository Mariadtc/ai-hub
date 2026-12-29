#!/bin/bash
set -euo pipefail
HUB_DIR="$(cd "$(dirname "$0")" && pwd)"
exec /usr/bin/open -na Ghostty --args --title="AI Hub" --working-directory="$HUB_DIR/workspace" --command="$HUB_DIR/Uruchom-AI-Hub.command"
