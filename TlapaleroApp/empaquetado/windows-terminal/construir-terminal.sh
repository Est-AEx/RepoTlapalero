#!/usr/bin/env bash
# Construye  dist/Instalar-TlapOS-Terminal-<version>.exe  (instalador de Windows de la terminal) con NSIS.
# Funciona desde Linux (sudo apt install nsis) o desde Windows (makensis). No necesita Windows para compilarse.
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(cd "$AQUI/../.." && pwd)"
VERSION="$(tr -d '[:space:]' < "$APP/empaquetado/VERSION")"
command -v makensis >/dev/null || { echo "Falta NSIS:  sudo apt install nsis" >&2; exit 1; }
mkdir -p "$APP/dist"
TMP="$(mktemp -d)"; trap '[[ -n "$TMP" && "$TMP" == /tmp/* ]] && rm -rf "$TMP"' EXIT
cp "$AQUI"/*.ps1 "$AQUI/tlapos-terminal.nsi" "$APP/empaquetado/icono/icono.ico" "$TMP/"
SALIDA="$APP/dist/Instalar-TlapOS-Terminal-$VERSION.exe"
( cd "$TMP" && makensis -V2 -DVERSION="$VERSION" -DSALIDA="$SALIDA" tlapos-terminal.nsi )
echo "Listo: $SALIDA ($(du -h "$SALIDA" | cut -f1))"
