#!/usr/bin/env bash
# Empaqueta el SERVIDOR en UN solo archivo instalador:  dist/instalar-tlapos-servidor-<version>.run
# No instala nada aquí. Ese archivo se copia a la computadora del servidor (Ubuntu Server) y se ejecuta allá:
#     sudo bash instalar-tlapos-servidor-1.0.0.run --modo local        (o  --modo red-privada)
# Acepta las mismas opciones que despliegue/instalar_servidor.sh (--modo, --red-privada, --lan, --puerto, --simular…).
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(cd "$AQUI/../.." && pwd)"                     # TlapaleroApp
VERSION="$(tr -d '[:space:]' < "$APP/empaquetado/VERSION")"
SALIDA="$APP/dist"; mkdir -p "$SALIDA"
ARCHIVO="$SALIDA/instalar-tlapos-servidor-$VERSION.run"

CARGA="$(mktemp)"; trap 'rm -f "$CARGA" "$ARCHIVO.tmp"' EXIT
tar -C "$(dirname "$APP")" -czf "$CARGA" \
  --exclude='*/data' --exclude='*/tests' --exclude='*/.venv*' --exclude='*/dist' --exclude='*/build' \
  --exclude='*/empaquetado' --exclude='*/__pycache__' --exclude='*/.pytest_cache' --exclude='*.pyc' \
  --transform 's,^TlapaleroApp,TlapaleroApp,' "$(basename "$APP")"

{
cat <<CABECERA
#!/usr/bin/env bash
# Instalador del SERVIDOR TlapOS $VERSION (archivo único). Uso:
#   sudo bash $(basename "$ARCHIVO") [--modo local|red-privada] [--red-privada CIDR] [--simular] [otras opciones]
#   bash $(basename "$ARCHIVO") --extraer CARPETA      # solo desempaqueta (para revisarlo antes)
set -euo pipefail
LINEA=\$(awk '/^__CARGA__\$/{print NR+1; exit}' "\$0")
if [[ "\${1:-}" == "--extraer" ]]; then
  DEST="\${2:?falta la carpeta}"; mkdir -p "\$DEST"; tail -n +"\$LINEA" "\$0" | tar -xzf - -C "\$DEST"
  echo "Desempaquetado en \$DEST/TlapaleroApp  (instalador: despliegue/instalar_servidor.sh)"; exit 0
fi
TMP="\$(mktemp -d /tmp/tlapos-servidor.XXXXXX)"
trap '[[ -n "\$TMP" && "\$TMP" == /tmp/tlapos-servidor.* ]] && rm -rf "\$TMP"' EXIT
tail -n +"\$LINEA" "\$0" | tar -xzf - -C "\$TMP"
echo "TlapOS servidor $VERSION: ejecutando el instalador…"
bash "\$TMP/TlapaleroApp/despliegue/instalar_servidor.sh" "\$@"
exit \$?
__CARGA__
CABECERA
cat "$CARGA"
} > "$ARCHIVO.tmp"
mv "$ARCHIVO.tmp" "$ARCHIVO"; chmod +x "$ARCHIVO"
( cd "$SALIDA" && sha256sum "$(basename "$ARCHIVO")" > "$(basename "$ARCHIVO").sha256" )
echo "Listo: $ARCHIVO  ($(du -h "$ARCHIVO" | cut -f1))"
echo "Suma de control: $(cut -c1-16 "$ARCHIVO.sha256")…  (cópiala junto con el archivo y verifica con: sha256sum -c)"
