#!/usr/bin/env bash
set -euo pipefail

ARCH="x64"
SKIP_TESTS=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --arch)
      ARCH="${2:-}"
      shift 2
      ;;
    --skip-tests)
      SKIP_TESTS=1
      shift
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

if [[ "$ARCH" != "x64" && "$ARCH" != "arm64" ]]; then
  echo "Unsupported architecture: $ARCH" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

HOST_ARCH="$(uname -m)"
case "$HOST_ARCH" in
  x86_64|amd64) HOST="x64" ;;
  aarch64|arm64) HOST="arm64" ;;
  *)
    echo "Unsupported host architecture: $HOST_ARCH" >&2
    exit 1
    ;;
esac
if [[ "$HOST" != "$ARCH" ]]; then
  echo "Cannot build $ARCH on a $HOST host" >&2
  exit 1
fi

PY="$ROOT/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  PY="$(command -v python3 || command -v python || true)"
fi
if [[ -z "$PY" || ! -x "$PY" ]]; then
  echo "Python not found. Run uv sync --locked --extra build first." >&2
  exit 1
fi
if ! "$PY" -c "import PyInstaller" >/dev/null 2>&1; then
  echo "PyInstaller is not installed. Run uv sync --locked --extra build first." >&2
  exit 1
fi

VERSION="$(PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}" "$PY" -c 'from segmentillion import __version__; print(__version__)')"
BUILD_ROOT="$ROOT/build/linux/$ARCH"
DIST_ROOT="$ROOT/dist"
mkdir -p "$DIST_ROOT"

if [[ "$SKIP_TESTS" -eq 0 ]]; then
  export QT_QPA_PLATFORM=offscreen
  "$PY" tests/run_all.py
  for suite in \
    packages/imgomni-pil/tests/run_all.py
  do
    "$PY" "$suite"
  done
fi

rm -rf "$BUILD_ROOT/pyinstaller" "$BUILD_ROOT/deb"
mkdir -p "$BUILD_ROOT/pyinstaller/dist" "$BUILD_ROOT/pyinstaller/work"

QT_QPA_PLATFORM=offscreen "$PY" -m PyInstaller \
  --noconfirm --clean \
  --distpath "$BUILD_ROOT/pyinstaller/dist" \
  --workpath "$BUILD_ROOT/pyinstaller/work" \
  Segmentillion.spec

APP_DIR="$BUILD_ROOT/pyinstaller/dist/Segmentillion"
if [[ ! -x "$APP_DIR/Segmentillion" ]]; then
  echo "PyInstaller output missing: $APP_DIR/Segmentillion" >&2
  exit 1
fi
QT_QPA_PLATFORM=offscreen "$APP_DIR/Segmentillion" --version

TARBALL="$DIST_ROOT/Segmentillion-$VERSION-$ARCH-linux-portable.tar.gz"
tar -C "$BUILD_ROOT/pyinstaller/dist" -czf "$TARBALL" Segmentillion

DEB_ARCH="amd64"
if [[ "$ARCH" == "arm64" ]]; then
  DEB_ARCH="arm64"
fi
STAGE="$BUILD_ROOT/deb/segmentillion_${VERSION}_${DEB_ARCH}"
mkdir -p \
  "$STAGE/DEBIAN" \
  "$STAGE/opt" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/mime/packages" \
  "$STAGE/usr/share/icons/hicolor/512x512/apps" \
  "$STAGE/usr/share/doc/segmentillion"

cp -a "$APP_DIR" "$STAGE/opt/segmentillion"
chmod 755 "$STAGE/opt/segmentillion/Segmentillion"
ln -s /opt/segmentillion/Segmentillion "$STAGE/usr/bin/segmentillion"
install -Dm644 installer/linux/segmentillion.desktop "$STAGE/usr/share/applications/segmentillion.desktop"
install -Dm644 installer/linux/segmentillion.xml "$STAGE/usr/share/mime/packages/segmentillion.xml"
install -Dm644 segmentillion_icon.png "$STAGE/usr/share/icons/hicolor/512x512/apps/segmentillion.png"
install -Dm644 LICENSE "$STAGE/usr/share/doc/segmentillion/copyright"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: segmentillion
Version: $VERSION
Section: editors
Priority: optional
Architecture: $DEB_ARCH
Maintainer: Berkay Gediz
Depends: libc6, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libdbus-1-3, libfontconfig1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xkb1, libxcb-xinerama0
Description: Segmentillion word processor
 Segmentillion is a PySide6 desktop word processor with rich-text editing,
 paginated and segmented document engines, offline AI assistance, and
 support for .segdoc4, .docx, .odt, .rtf, .msg, Markdown, and text files.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-mime-database >/dev/null 2>&1; then
  update-mime-database /usr/share/mime
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications
fi
exit 0
EOF
chmod 755 "$STAGE/DEBIAN/postinst"

cat > "$STAGE/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-mime-database >/dev/null 2>&1; then
  update-mime-database /usr/share/mime
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications
fi
exit 0
EOF
chmod 755 "$STAGE/DEBIAN/postrm"

DEB_PATH="$DIST_ROOT/segmentillion_${VERSION}_${DEB_ARCH}.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$DEB_PATH"

CHECKSUM="$DIST_ROOT/SHA256SUMS-$VERSION-$ARCH-linux.txt"
: > "$CHECKSUM"
for artifact in "$TARBALL" "$DEB_PATH"; do
  (cd "$DIST_ROOT" && sha256sum "$(basename "$artifact")") >> "$CHECKSUM"
done

echo "Built artifacts:"
for artifact in "$TARBALL" "$DEB_PATH" "$CHECKSUM"; do
  echo "  $artifact"
done
