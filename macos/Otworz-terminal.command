#!/bin/bash
HUB_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$HUB_DIR/workspace"
exec "$HUB_DIR/bin/deck"
