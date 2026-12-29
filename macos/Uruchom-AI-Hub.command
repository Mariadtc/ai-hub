#!/bin/bash
set -euo pipefail
HUB_DIR="$(cd "$(dirname "$0")" && pwd)"
exec /usr/bin/python3 "$HUB_DIR/bin/terminal_hub.py" launch
