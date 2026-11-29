#!/usr/bin/env bash
set -euo pipefail

echo "Select installer language / Выберите язык установщика:"
echo "  1) Русский (ru)"
echo "  2) English (en)"
read -rp "> " LANG_CHOICE

if [[ "${LANG_CHOICE:-1}" == "2" ]]; then
  LANG_CODE="en"
  MSG_INSTALLING="Installing Seasons Desktop to /opt/seasons-desktop..."
  MSG_DONE="Done! Run 'seasons-desktop' or launch it from your Applications menu."
else
  LANG_CODE="ru"
  MSG_INSTALLING="Установка Seasons Desktop в /opt/seasons-desktop..."
  MSG_DONE="Готово! Запустите 'seasons-desktop' или найдите его в меню приложений."
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "$MSG_INSTALLING"

sudo mkdir -p /opt/seasons-desktop /usr/local/bin /usr/share/applications /usr/share/icons/hicolor/256x256/apps
sudo cp -r "$SCRIPT_DIR/SeasonsDesktop/"* /opt/seasons-desktop/
if [[ -f "$SCRIPT_DIR/icon.png" ]]; then
  sudo cp "$SCRIPT_DIR/icon.png" /usr/share/icons/hicolor/256x256/apps/seasons-desktop.png
fi

sudo tee /usr/local/bin/seasons-desktop >/dev/null <<'EOF'
#!/usr/bin/env bash
exec /opt/seasons-desktop/SeasonsDesktop "$@"
EOF
sudo chmod +x /usr/local/bin/seasons-desktop

sudo tee /usr/share/applications/seasons-desktop.desktop >/dev/null <<'EOF'
[Desktop Entry]
Type=Application
Name=Seasons Desktop
Comment=Weather-synced seasons desktop overlay
Exec=/usr/local/bin/seasons-desktop
Icon=seasons-desktop
Terminal=false
Categories=Utility;
EOF

CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/seasons-desktop"
mkdir -p "$CFG_DIR"
if [[ ! -f "$CFG_DIR/config.json" ]]; then
  printf '{"language": "%s"}\n' "$LANG_CODE" > "$CFG_DIR/config.json"
fi

echo "$MSG_DONE"
