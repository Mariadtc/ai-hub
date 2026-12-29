#!/bin/bash
HUB_DIR="$(cd "$(dirname "$0")" && pwd)"
exec /usr/bin/python3 "$HUB_DIR/bin/panel.py"
