#!/usr/bin/env bash
# Removes the app-menu entry. Saved collections are not touched.
set -euo pipefail
rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/postwoman.desktop"
echo "Removed from the app menu. Your data is still in ${XDG_DATA_HOME:-$HOME/.local/share}/postwoman/"
