#!/usr/bin/env bash
# Empaqueta la app Android en un APK instalable (NO la instala).
#   bash tools/empaquetar_apk.sh              # APK de prueba (firma de depuración): sirve para instalar en tus teléfonos
#   bash tools/empaquetar_apk.sh release      # APK firmado con TU llave (para guardar/distribuir de forma estable)
#   bash tools/empaquetar_apk.sh crear-llave  # crea tu llave de firma (una sola vez; GUÁRDALA y respáldala)
# Resultado en  TlapaleroMovil/dist/  (con su suma de control).  Requiere JDK 17+ y Android SDK (ver GUIA_APP_ANDROID.md).
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; RAIZ="$(cd "$AQUI/.." && pwd)"; cd "$RAIZ"
MODO="${1:-debug}"
LLAVE="${TLAPOS_LLAVE:-$HOME/.tlapos/tlapos-firma.jks}"
GRADLE="gradle"; [[ -x ./gradlew ]] && GRADLE="./gradlew"
VERSION="$(grep -oE 'versionName *= *"[^"]+"' app/build.gradle.kts | head -1 | sed -E 's/.*"([^"]+)"/\1/')"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$(sed -n 's/^sdk.dir=//p' local.properties 2>/dev/null || true)}}"
mkdir -p dist

if [[ "$MODO" == "crear-llave" ]]; then
  [[ -e "$LLAVE" ]] && { echo "Ya existe $LLAVE (no se sobrescribe)."; exit 1; }
  mkdir -p "$(dirname "$LLAVE")"
  keytool -genkeypair -v -keystore "$LLAVE" -alias tlapos -keyalg RSA -keysize 4096 -validity 36500 -dname "CN=TlapOS"
  echo "Llave creada: $LLAVE   ← respáldala (USB) y NO la subas al repo. Sin ella no podrás actualizar la app sin desinstalarla."
  exit 0
fi

case "$MODO" in
  debug)
    $GRADLE --no-daemon -q :app:assembleDebug
    APK="app/build/outputs/apk/debug/app-debug.apk"; DESTINO="dist/TlapOS-$VERSION-prueba.apk" ;;
  release)
    [[ -f "$LLAVE" ]] || { echo "No hay llave en $LLAVE. Crea una con:  bash tools/empaquetar_apk.sh crear-llave"; exit 1; }
    [[ -n "$SDK" ]] || { echo "No encuentro el Android SDK (ANDROID_HOME)."; exit 1; }
    BT="$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)"
    $GRADLE --no-daemon -q :app:assembleRelease
    SIN="app/build/outputs/apk/release/app-release-unsigned.apk"; ALINEADO="dist/.alineado.apk"
    "$BT/zipalign" -f -p 4 "$SIN" "$ALINEADO"
    DESTINO="dist/TlapOS-$VERSION.apk"
    # La contraseña se pide aquí o se toma de TLAPOS_LLAVE_CLAVE (variable de entorno).
    if [[ -n "${TLAPOS_LLAVE_CLAVE:-}" ]]; then
      "$BT/apksigner" sign --ks "$LLAVE" --ks-key-alias tlapos --ks-pass env:TLAPOS_LLAVE_CLAVE --out "$DESTINO" "$ALINEADO"
    else
      "$BT/apksigner" sign --ks "$LLAVE" --ks-key-alias tlapos --out "$DESTINO" "$ALINEADO"
    fi
    rm -f "$ALINEADO"; "$BT/apksigner" verify "$DESTINO" && echo "Firma verificada."
    APK="" ;;
  *) echo "Uso: $0 [debug|release|crear-llave]"; exit 2 ;;
esac
[[ -n "${APK:-}" ]] && cp "$APK" "$DESTINO"
( cd dist && sha256sum "$(basename "$DESTINO")" > "$(basename "$DESTINO").sha256" )
echo "Listo: $RAIZ/$DESTINO  ($(du -h "$DESTINO" | cut -f1))"
