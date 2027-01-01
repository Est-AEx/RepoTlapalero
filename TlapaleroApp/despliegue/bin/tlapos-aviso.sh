# /etc/profile.d/tlapos-aviso.sh — al entrar el administrador (teclado o SSH), avisa si el servidor de TlapOS está apagado.
[ -n "${PS1:-}" ] || return 0
command -v systemctl >/dev/null 2>&1 || return 0
[ "$(id -u)" -eq 0 ] || id -nG 2>/dev/null | tr ' ' '\n' | grep -qx sudo || return 0
[ "${USER:-}" = "terminal" ] && return 0
if ! systemctl is-active --quiet tlapalero-servidor 2>/dev/null; then
  echo
  echo "  ⚠  El servidor de TlapOS está APAGADO."
  if [ -t 0 ] && [ -z "${TLAPOS_NO_PREGUNTAR:-}" ]; then
    printf '  ¿Iniciarlo ahora? [S/n] '
    read -r _r
    case "${_r:-S}" in [sS]*|"") sudo tlapos-iniciar ;; *) echo "  Cuando quieras:  sudo tlapos-iniciar" ;; esac
  else
    echo "  Para iniciarlo:  sudo tlapos-iniciar"
  fi
  echo
fi
