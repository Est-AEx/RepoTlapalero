#!/usr/bin/env bash
# Instala el servidor de la tlapalería en Ubuntu Server (probado el diseño para 24.04 y 26.04 LTS) o Debian.
# Es repetible: puedes volver a correrlo para actualizar el código sin perder datos ni configuración.
#
#   sudo bash despliegue/instalar_servidor.sh              # instala
#   bash despliegue/instalar_servidor.sh --simular         # solo muestra lo que haría (no cambia nada)
#
set -euo pipefail

SIMULAR=0
SIN_UFW=0
PUERTO=8765
LAN_EXTRA=""
REINICIO="03:30"
MODO="local"
RED_PRIVADA="100.64.0.0/10"
ARRANQUE="preguntar"
SIN_SSH=0

uso() {
  cat <<'USO'
Uso: instalar_servidor.sh [opciones]
  --simular            muestra los pasos sin ejecutar nada
  --puerto N           puerto del servidor (por defecto 8765)
  --modo M             local (solo la red del negocio, por omisión) | red-privada (además la VPN, sin ventas desde ella)
  --red-privada CIDR   rango de la VPN (por omisión 100.64.0.0/10 de Tailscale; con WireGuard el tuyo)
  --lan CIDR           red local extra desde la que se permite SSH (por defecto ya se permiten las redes privadas)
  --reinicio HH:MM     hora del reinicio automático tras actualizaciones de seguridad (por defecto 03:30)
  --arranque A         preguntar (por omisión: al encender la compu, el servidor espera a que lo inicies con «sudo tlapos-iniciar»)
                       | automatico (arranca solo, igual que la última vez)
  --sin-terminales     no prepara el acceso por SSH de las terminales de Windows
  --sin-ufw            no configura el cortafuegos
USO
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --simular) SIMULAR=1 ;;
    --sin-ufw) SIN_UFW=1 ;;
    --sin-terminales) SIN_SSH=1 ;;
    --arranque) ARRANQUE="${2:?falta preguntar o automatico}"; shift ;;
    --puerto) PUERTO="${2:?falta el número de puerto}"; shift ;;
    --modo) MODO="${2:?falta el modo}"; shift ;;
    --red-privada) RED_PRIVADA="${2:?falta la red}"; shift ;;
    --lan) LAN_EXTRA="${2:?falta la red}"; shift ;;
    --reinicio) REINICIO="${2:?falta la hora}"; shift ;;
    -h|--help) uso; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; uso >&2; exit 1 ;;
  esac
  shift
done

case "$ARRANQUE" in preguntar|automatico) ;; *) echo "--arranque debe ser preguntar o automatico" >&2; exit 1 ;; esac
case "$MODO" in local|red-privada) ;; *) echo "--modo debe ser local o red-privada" >&2; exit 1 ;; esac

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FUENTE="$(cd "$AQUI/.." && pwd)"
USUARIO=tlapalero
DIR_APP=/opt/tlapalero
DIR_DATOS=/var/lib/tlapalero
DIR_RESP=/var/backups/tlapalero
DIR_CFG=/etc/tlapalero

paso() { printf '\n==> %s\n' "$*"; }
aviso() { printf '   ⚠ %s\n' "$*"; }
ejecutar() {
  if [[ $SIMULAR -eq 1 ]]; then printf '   [simular] %s\n' "$*"; else "$@"; fi
}
escribir() {  # escribir RUTA MODO  (el contenido llega por la entrada estándar)
  local ruta="$1" modo="$2"
  if [[ $SIMULAR -eq 1 ]]; then cat >/dev/null; printf '   [simular] escribiría %s (modo %s)\n' "$ruta" "$modo"; return; fi
  # Se pasa por un archivo temporal: en Ubuntu 26.04 «install» (versión en Rust) no acepta /dev/stdin cuando es una tubería.
  local tmp; tmp="$(mktemp)"
  cat >"$tmp"
  install -m "$modo" "$tmp" "$ruta"
  rm -f "$tmp"
}

paso "Comprobaciones"
if [[ $SIMULAR -eq 0 && $EUID -ne 0 ]]; then echo "Corre este script con sudo." >&2; exit 1; fi
if [[ -r /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  case "${ID:-}" in
    ubuntu|debian) echo "   Sistema: ${PRETTY_NAME:-$ID}" ;;
    *) aviso "Sistema no probado (${PRETTY_NAME:-desconocido}); se recomienda Ubuntu Server LTS." ;;
  esac
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
  if [[ $SIMULAR -eq 1 ]]; then aviso "Python 3.12+ no está instalado todavía (el paso de paquetes lo instalaría)."; else
    echo "   Python $(python3 -V 2>&1) es anterior a 3.12; se instalará con apt si el sistema lo ofrece."; fi
fi
[[ -f "$FUENTE/requirements.txt" && -d "$FUENTE/tlapalero" ]] || { echo "No encuentro el código en $FUENTE" >&2; exit 1; }

paso "Paquetes del sistema"
ejecutar apt-get update
ejecutar env DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv python3-pip sqlite3 ufw \
  unattended-upgrades smartmontools ca-certificates curl openssh-server

paso "Usuario sin acceso y carpetas"
if ! id "$USUARIO" >/dev/null 2>&1; then
  ejecutar useradd --system --home-dir "$DIR_DATOS" --shell /usr/sbin/nologin "$USUARIO"
fi
ejecutar install -d -o "$USUARIO" -g "$USUARIO" -m 750 "$DIR_DATOS" "$DIR_RESP"
ejecutar install -d -o root -g root -m 755 "$DIR_APP" "$DIR_APP/app" "$DIR_CFG"

paso "Código de la aplicación (sin tocar datos ni configuración)"
if [[ $SIMULAR -eq 1 ]]; then
  echo "   [simular] copiaría $FUENTE → $DIR_APP/app (sin data/, tests/, .venv/)"
else
  rm -rf "$DIR_APP/app/tlapalero"
  tar -C "$FUENTE" --exclude=./data --exclude=./tests --exclude=./.venv --exclude=__pycache__ --exclude=.pytest_cache -cf - . \
    | tar -C "$DIR_APP/app" -xf -
  chown -R root:root "$DIR_APP/app"
fi

paso "Entorno de Python y dependencias del servidor (sin la parte gráfica)"
ejecutar python3 -m venv "$DIR_APP/venv"
ejecutar "$DIR_APP/venv/bin/pip" install --quiet --upgrade pip
ejecutar "$DIR_APP/venv/bin/pip" install --quiet -r "$DIR_APP/app/requirements.txt" -r "$DIR_APP/app/requirements-server.txt"

paso "Configuración (no se sobrescribe si ya existe)"
if [[ -f "$DIR_CFG/servidor.env" ]]; then
  echo "   $DIR_CFG/servidor.env ya existe: se conserva."
else
  ESCUCHAR="127.0.0.1"; [[ "$MODO" == "red-privada" ]] && ESCUCHAR="0.0.0.0"
  sed -e "s/^TLAPALERO_PUERTO=.*/TLAPALERO_PUERTO=$PUERTO/" -e "s/^TLAPALERO_MODO=.*/TLAPALERO_MODO=$MODO/" \
      -e "s#^TLAPALERO_RED_PRIVADA=.*#TLAPALERO_RED_PRIVADA=$RED_PRIVADA#" -e "s/^TLAPALERO_ESCUCHAR=.*/TLAPALERO_ESCUCHAR=$ESCUCHAR/" "$AQUI/servidor.env.ejemplo" | escribir "$DIR_CFG/servidor.env" 640
  ejecutar chgrp "$USUARIO" "$DIR_CFG/servidor.env"
fi

paso "Comandos para el administrador (tlapos-iniciar, tlapos-agregar-terminal, tlapos-terminales)"
ejecutar install -d -o root -g root -m 755 "$DIR_APP/bin"
for f in tlapos-consola tlapos-iniciar tlapos-agregar-terminal tlapos-terminales; do
  escribir "$DIR_APP/bin/$f" 755 <"$AQUI/bin/$f"
done
for f in tlapos-iniciar tlapos-agregar-terminal tlapos-terminales; do ejecutar ln -sf "$DIR_APP/bin/$f" "/usr/local/bin/$f"; done
escribir /etc/profile.d/tlapos-aviso.sh 644 <"$AQUI/bin/tlapos-aviso.sh"

paso "Servicios de systemd (servidor + respaldo diario)"
for f in tlapalero-servidor.service tlapalero-respaldo.service tlapalero-respaldo.timer; do
  escribir "/etc/systemd/system/$f" 644 <"$AQUI/$f"
done
ejecutar systemctl daemon-reload
ejecutar systemctl enable --now tlapalero-respaldo.timer
if [[ "$ARRANQUE" == "automatico" ]]; then
  ejecutar systemctl enable tlapalero-servidor.service
else
  echo "   Arranque «preguntar»: el servidor NO arranca solo al encender; se inicia con  sudo tlapos-iniciar  (te pregunta el modo)."
  ejecutar systemctl disable tlapalero-servidor.service
fi
# Se intenta arrancar; si se niega por seguridad (sin usuarios / clave provisional) no es un error de la instalación.
if [[ $SIMULAR -eq 0 ]]; then systemctl restart tlapalero-servidor.service || aviso "El servidor no arrancó todavía (ver el resumen final)."; fi

paso "Actualizaciones de seguridad automáticas y reinicio de madrugada ($REINICIO)"
escribir /etc/apt/apt.conf.d/20auto-upgrades 644 <<'AUTO'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
AUTO
# En modo «preguntar» NO se reinicia sola (si lo hiciera, el servidor quedaría apagado hasta que alguien lo inicie): las
# actualizaciones se instalan y se estrenan la próxima vez que apagues y enciendas la computadora.
REINICIAR=true; [[ "$ARRANQUE" == "preguntar" ]] && REINICIAR=false
escribir /etc/apt/apt.conf.d/52tlapalero-actualizaciones 644 <<REINI
Unattended-Upgrade::Automatic-Reboot "$REINICIAR";
Unattended-Upgrade::Automatic-Reboot-WithUsers "$REINICIAR";
Unattended-Upgrade::Automatic-Reboot-Time "$REINICIO";
REINI

if [[ $SIN_SSH -eq 0 ]]; then
paso "Terminales por SSH (usuario «terminal»: solo puede abrir la consola de TlapOS, con llave, sin contraseña)"
if ! id terminal >/dev/null 2>&1; then
  ejecutar useradd --create-home --home-dir /home/terminal --shell /bin/bash terminal
  ejecutar passwd -l terminal
fi
ejecutar install -d -o terminal -g terminal -m 700 /home/terminal/.ssh
escribir /etc/sudoers.d/tlapos-terminal 440 <<'SUDOERS'
# La terminal solo puede lanzar la consola de TlapOS como el usuario del servicio (y conserva la IP de origen para limitar por VPN).
Defaults:terminal env_keep += "SSH_CLIENT SSH_CONNECTION"
terminal ALL=(tlapalero) NOPASSWD: /opt/tlapalero/bin/tlapos-consola
SUDOERS
if [[ $SIMULAR -eq 0 ]]; then visudo -cf /etc/sudoers.d/tlapos-terminal >/dev/null || { rm -f /etc/sudoers.d/tlapos-terminal; echo "sudoers inválido: se quitó" >&2; exit 1; }; fi
escribir /etc/ssh/sshd_config.d/60-tlapos-terminal.conf 644 <<'SSHD'
# Terminales de TlapOS: nada más que la consola, con llave. «Match all» al final evita que esta regla afecte a otras configuraciones.
Match User terminal
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    PubkeyAuthentication yes
    AuthenticationMethods publickey
    PermitTTY yes
    AllowTcpForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
    PermitUserRC no
    ClientAliveInterval 30
    ClientAliveCountMax 4
    ForceCommand sudo -n -u tlapalero /opt/tlapalero/bin/tlapos-consola
Match all
SSHD
if [[ $SIMULAR -eq 0 ]]; then
  if sshd -t 2>/tmp/sshd-prueba.txt; then systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || true
  else rm -f /etc/ssh/sshd_config.d/60-tlapos-terminal.conf; aviso "sshd rechazó la configuración de terminales (se quitó): $(cat /tmp/sshd-prueba.txt)"; fi
fi
fi

paso "Que la computadora nunca se suspenda"
ejecutar systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target

if [[ $SIN_UFW -eq 0 ]]; then
  paso "Cortafuegos (ufw): todo cerrado salvo SSH y el servidor desde la red del local; la VPN (tailscale0) solo en modo red-privada"
  cliente_ssh="${SSH_CONNECTION:-}"
  cliente_ssh="${cliente_ssh%% *}"
  seguro=1
  if [[ -n "${SSH_CONNECTION:-}" ]]; then
    case "$cliente_ssh" in
      192.168.*|10.*|172.1[6-9].*|172.2[0-9].*|172.3[0-1].*|100.6[4-9].*|100.[7-9][0-9].*|100.1[0-1][0-9].*|100.12[0-7].*|127.*|::1) ;;
      *) seguro=0 ;;
    esac
  fi
  if [[ $seguro -eq 0 ]]; then
    aviso "Estás conectado por SSH desde $cliente_ssh (fuera de redes privadas): para no dejarte fuera NO activo el cortafuegos."
    aviso "Vuelve a correr este script (sin --sin-ufw) desde el teclado de la computadora o desde la red local para activarlo."
  else
    ejecutar ufw default deny incoming
    ejecutar ufw default allow outgoing
    for red in 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12 ${LAN_EXTRA:+"$LAN_EXTRA"}; do
      ejecutar ufw allow from "$red" to any port 22 proto tcp
      ejecutar ufw allow from "$red" to any port "$PUERTO" proto tcp          # las cajas del local
    done
    if [[ "$MODO" == "red-privada" ]]; then
      ejecutar ufw allow in on tailscale0 to any port 22 proto tcp
      ejecutar ufw allow in on tailscale0 to any port "$PUERTO" proto tcp     # teléfonos/tabletas por la VPN (solo cotizar e inventario)
    fi
    ejecutar ufw --force enable
  fi
fi

paso "Listo. Siguientes pasos (detalle en despliegue/GUIA_SERVIDOR.md, sección 6)"
cat <<RESUMEN
   1) Crear al usuario root (una sola vez):
        sudo -u $USUARIO env TLAPALERO_DATOS=$DIR_DATOS $DIR_APP/venv/bin/python $DIR_APP/app/run_cli.py sembrar-root-provisional
      y entrar con la consola para CAMBIAR la contraseña provisional:
        sudo -u $USUARIO env TLAPALERO_DATOS=$DIR_DATOS $DIR_APP/venv/bin/python $DIR_APP/app/run_cli.py     (menú 22)
   2) Cada día que enciendas esta computadora:
        sudo tlapos-iniciar
      Te muestra cómo corrió la última vez y pregunta si arrancar IGUAL o ELEGIR de nuevo el modo (local / red privada).
      (Modo inicial instalado: $MODO; arranque al encender: $ARRANQUE. Para cambiarlo:  sudo tlapos-iniciar --arranque automatico|preguntar)
   3) Terminales de Windows por SSH: en cada computadora se instala «Instalar-TlapOS-Terminal», que muestra una llave; aquí se autoriza con
        sudo tlapos-agregar-terminal 'ssh-ed25519 AAAA…' NOMBRE_DE_LA_COMPU        (ver todas:  sudo tlapos-terminales)
   4) Comprobar:   curl http://127.0.0.1:$PUERTO/salud    y    journalctl -u tlapalero-servidor -n 30
   5) Probar un respaldo YA:   sudo systemctl start tlapalero-respaldo && ls -l $DIR_RESP
RESUMEN
