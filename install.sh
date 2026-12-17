#!/usr/bin/env bash
# Adds Postwoman to the Ubuntu app menu, running from this folder.
set -euo pipefail
dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$apps"
cat > "$apps/postwoman.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Postwoman
Comment=Lightweight REST API client
Exec=/usr/bin/python3 -m postwoman
Path=$dir
Icon=$dir/postwoman/ui/icon.svg
Terminal=false
Categories=Development;
StartupWMClass=postwoman
DESKTOP
echo "Installed. Search for 'Postwoman' in your app menu."
