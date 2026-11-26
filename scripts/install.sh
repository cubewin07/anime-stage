#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BIN_DIR="${HOME}/.local/bin"

echo "Syncing anime-stage environment with uv..."
uv sync --project "$REPO_DIR"

chmod +x "$REPO_DIR/scripts/anime-stage" "$REPO_DIR/scripts/anime-import"

mkdir -p "$BIN_DIR"
ln -sf "$REPO_DIR/scripts/anime-stage" "$BIN_DIR/anime-stage"
ln -sf "$REPO_DIR/scripts/anime-import" "$BIN_DIR/anime-import"

echo "Installed symlinks:"
echo "  $BIN_DIR/anime-stage -> $REPO_DIR/scripts/anime-stage"
echo "  $BIN_DIR/anime-import -> $REPO_DIR/scripts/anime-import"

if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo "Note: add $BIN_DIR to your PATH if not already present."
fi
