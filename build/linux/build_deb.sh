#!/usr/bin/env bash
set -euo pipefail

APP_NAME="seasons-desktop"
VERSION="0.1.0"
ARCH="amd64"
PKG_DIR="dist/${APP_NAME}_${VERSION}_${ARCH}"

rm -rf "$PKG_DIR"
mkdir -p "$PKG_DIR/DEBIAN"
mkdir -p "$PKG_DIR/opt/seasons-desktop"
mkdir -p "$PKG_DIR/usr/local/bin"
mkdir -p "$PKG_DIR/usr/share/applications"

cp -r dist/SeasonsDesktop/* "$PKG_DIR/opt/seasons-desktop/"

cat > "$PKG_DIR/usr/local/bin/seasons-desktop" <<'EOF'
#!/usr/bin/env bash
exec /opt/seasons-desktop/SeasonsDesktop "$@"
EOF
chmod +x "$PKG_DIR/usr/local/bin/seasons-desktop"

cat > "$PKG_DIR/usr/share/applications/seasons-desktop.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Seasons Desktop
Comment=Living weather-synced seasons desktop overlay
Exec=/usr/local/bin/seasons-desktop
Terminal=false
Categories=Utility;
EOF

cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: ${APP_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: Seasons Desktop
Depends: libegl1, libgl1, libxkbcommon-x11-0
Description: Living weather-synced seasons desktop overlay for Linux
EOF

dpkg-deb --build "$PKG_DIR" "dist/${APP_NAME}_${VERSION}_${ARCH}.deb"
