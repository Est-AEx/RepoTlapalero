#!/usr/bin/env bash
# Construye el programa de ESCRITORIO para Ubuntu/Debian (no instala nada en esta computadora).
#
# Resultado (en TlapaleroApp/dist/):
#   tlapos_<versión>_amd64.deb          instalador para Ubuntu/Debian:  sudo apt install ./tlapos_1.1.0_amd64.deb
#   TlapOS-<versión>-linux-x86_64.tar.gz   versión portátil (descomprimir y ejecutar ./TlapOS/TlapOS)
#
# Requisitos (una sola vez):  sudo apt install python3 python3-venv python3-pip dpkg-dev
#   (PySide6 necesita en el equipo donde se EJECUTA: libxcb-cursor0; el .deb ya lo declara como dependencia)
#
# Uso:
#   bash TlapaleroApp/empaquetado/linux/construir.sh              # programa + .deb + .tar.gz
#   bash TlapaleroApp/empaquetado/linux/construir.sh --con-pruebas
#   bash TlapaleroApp/empaquetado/linux/construir.sh --sin-deb    # solo la carpeta dist/TlapOS y el .tar.gz
#
# PyInstaller no compila para otro sistema: esto produce binarios de LINUX. Para Windows usa windows/construir.ps1
# (o el flujo de GitHub .github/workflows/compilar.yml, que arma todo sin que tengas Windows).
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(cd "$AQUI/../.." && pwd)"                       # TlapaleroApp
VERSION="$(tr -d '[:space:]' < "$APP/empaquetado/VERSION")"
CON_PRUEBAS=0; SIN_DEB=0
for a in "$@"; do case "$a" in --con-pruebas) CON_PRUEBAS=1;; --sin-deb) SIN_DEB=1;; -h|--help) sed -n 2,17p "${BASH_SOURCE[0]}"; exit 0;; *) echo "Opción desconocida: $a" >&2; exit 2;; esac; done
cd "$APP"
echo "== TlapOS $VERSION (Linux): construyendo desde $APP"

# 1) Entorno aislado (no toca el Python del sistema)
[[ -d .venv-empaquetado ]] || python3 -m venv .venv-empaquetado
PIP=.venv-empaquetado/bin/pip; PY=.venv-empaquetado/bin/python
"$PIP" install --quiet --upgrade pip
"$PIP" install --quiet -r requirements-gui.txt pyinstaller
if [[ $CON_PRUEBAS == 1 ]]; then
  "$PIP" install --quiet -r requirements-dev.txt
  QT_QPA_PLATFORM=offscreen "$PY" -m pytest tests -q -p no:cacheprovider
fi

# 2) Programa congelado  ->  dist/TlapOS/{TlapOS,TlapOS-Consola}
rm -rf dist/TlapOS
"$PY" -m PyInstaller --noconfirm --distpath dist --workpath build empaquetado/tlapos.spec
[[ -x dist/TlapOS/TlapOS ]] || { echo "No se generó dist/TlapOS/TlapOS" >&2; exit 1; }
echo "== Programa listo en dist/TlapOS"

# 3) Versión portátil
tar -C dist -czf "dist/TlapOS-$VERSION-linux-x86_64.tar.gz" TlapOS
echo "== dist/TlapOS-$VERSION-linux-x86_64.tar.gz"
[[ $SIN_DEB == 1 ]] && exit 0

# 4) Paquete .deb:  /opt/tlapos (programa), /usr/bin/tlapos y /usr/bin/tlapos-consola, acceso directo e icono
command -v dpkg-deb >/dev/null || { echo "Falta dpkg-deb (sudo apt install dpkg-dev); usa --sin-deb" >&2; exit 1; }
ARQ="$(dpkg --print-architecture)"
RAIZ_DEB="build/deb"; rm -rf "$RAIZ_DEB"
mkdir -p "$RAIZ_DEB/DEBIAN" "$RAIZ_DEB/opt" "$RAIZ_DEB/usr/bin" "$RAIZ_DEB/usr/share/applications" "$RAIZ_DEB/usr/share/icons/hicolor/256x256/apps"
cp -a dist/TlapOS "$RAIZ_DEB/opt/tlapos"
ln -s /opt/tlapos/TlapOS "$RAIZ_DEB/usr/bin/tlapos"
ln -s /opt/tlapos/TlapOS-Consola "$RAIZ_DEB/usr/bin/tlapos-consola"
# el icono se genera aquí a partir del .ico (los .png no se guardan en git)
"$PY" - "$APP/empaquetado/icono/icono.ico" "$RAIZ_DEB/usr/share/icons/hicolor/256x256/apps/tlapos.png" <<'PYEOF'
import sys
from PIL import Image
im = Image.open(sys.argv[1])
try: im.size = max(im.ico.sizes())
except Exception: pass
im = im.convert("RGBA"); im.thumbnail((256, 256)); im.save(sys.argv[2], "PNG")
PYEOF
cat > "$RAIZ_DEB/usr/share/applications/tlapos.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=TlapOS
Comment=Catálogo, precios, inventario y ventas
Exec=/usr/bin/tlapos
Icon=tlapos
Terminal=false
Categories=Office;
DESK
TAM="$(du -sk "$RAIZ_DEB/opt" | cut -f1)"
cat > "$RAIZ_DEB/DEBIAN/control" <<CTRL
Package: tlapos
Version: $VERSION
Section: misc
Priority: optional
Architecture: $ARQ
Installed-Size: $TAM
Depends: libxcb-cursor0, libegl1, libxkbcommon-x11-0, libglib2.0-0
Maintainer: TlapOS <tlapos@localhost>
Description: TlapOS - catálogo, precios, inventario y ventas para tlapalería
 Programa de escritorio (gráfico y de consola). Los datos de cada usuario viven en
 ~/.local/share/TlapOS/data; actualizar o desinstalar el paquete no los borra.
CTRL
chmod 0755 "$RAIZ_DEB/DEBIAN"
DEB="dist/tlapos_${VERSION}_${ARQ}.deb"
dpkg-deb --root-owner-group --build "$RAIZ_DEB" "$DEB" >/dev/null
echo
echo "== LISTO: $APP/$DEB"
echo "   Instalar:  sudo apt install ./$(basename "$DEB")      Desinstalar:  sudo apt remove tlapos"
