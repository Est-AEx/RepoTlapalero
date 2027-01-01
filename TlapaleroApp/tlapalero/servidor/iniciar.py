"""Iniciador interactivo del servidor (``tlapos-iniciar``): pregunta cómo arrancar y deja todo listo.

Cada vez que se enciende la computadora del servidor:
    sudo tlapos-iniciar
muestra cómo corrió la última vez y pregunta si arrancar IGUAL o ELEGIR de nuevo el modo (local / red privada).
Escribe la elección en ``/etc/tlapalero/arranque.env`` (que lee el servicio de systemd) y reinicia el servicio.
"""
from __future__ import annotations

import argparse
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable

from . import estado as _estado
from .web import MODOS, RED_PRIVADA_POR_OMISION, redes_privadas

ARRANQUE_ENV = "/etc/tlapalero/arranque.env"
SERVIDOR_ENV = "/etc/tlapalero/servidor.env"
SERVICIO = "tlapalero-servidor"
PUERTO_POR_OMISION = 8765


def ip_local() -> str:
    """Dirección de esta computadora en la red del negocio (sin mandar nada: solo pregunta qué ruta usaría)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def leer_env(ruta) -> dict:
    d = {}
    try:
        for linea in Path(ruta).read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Z_]+)=(.*)", linea)
            if m and not linea.lstrip().startswith("#"):
                d[m.group(1)] = m.group(2).strip().strip('"')
    except OSError:
        pass
    return d


def escribir_env(ruta, valores: dict) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cuerpo = "# Generado por tlapos-iniciar: la ÚLTIMA elección de arranque (pisa a servidor.env). No es necesario editarlo.\n" + \
             "".join(f"{k}={v}\n" for k, v in valores.items())
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(cuerpo, encoding="utf-8")
    os.chmod(tmp, 0o640)
    os.replace(tmp, ruta)


def describir(e: dict) -> str:
    if not e:
        return "No hay un arranque anterior registrado."
    limpio = {True: "se cerró bien", False: "NO se cerró bien (apagón o apagado forzado)"}.get(e.get("cierre_limpio"), "—")
    modo = "LOCAL (solo la red del negocio)" if e.get("modo") == "local" else f"RED PRIVADA (VPN {e.get('red_privada')}; sin ventas desde la VPN)"
    return (f"Última vez: modo {modo}\n  escuchando en {e.get('escuchar')}:{e.get('puerto')}, inició {e.get('ultimo_inicio', '?')}, {limpio}.")


def _preguntar(entrada: Callable, salida: Callable, texto: str, defecto: str = "") -> str:
    r = entrada(f"{texto}" + (f" [{defecto}]" if defecto else "") + ": ").strip()
    return r or defecto


def _util(direccion) -> bool:
    """Una dirección sirve para atender a la red del local si no es la de «solo esta computadora» ni «todas»."""
    return bool(direccion) and direccion not in ("0.0.0.0", "::", "localhost") and not str(direccion).startswith("127.")


def elegir(previo: dict, entrada: Callable = input, salida: Callable = print, *, ip: str | None = None) -> dict | None:
    """Conversa con el usuario y devuelve {'modo','escuchar','puerto','red_privada'} o None si cancela."""
    ip = ip or ip_local()
    salida("\n" + describir(previo))
    if previo:
        salida("\n  1) Arrancar IGUAL que la última vez")
        salida("  2) Elegir el modo de nuevo")
        salida("  3) Cancelar")
        op = _preguntar(entrada, salida, "Elige", "1")
        if op == "3":
            return None
        if op == "1":
            escuchar = previo.get("escuchar", ip)
            if previo.get("modo", "local") == "local" and not _util(escuchar):
                escuchar = ip                   # un arranque anterior solo en 127.0.0.1 no atiende a nadie más: se usa la IP del local
            return {"modo": previo.get("modo", "local"), "escuchar": escuchar, "puerto": int(previo.get("puerto", PUERTO_POR_OMISION)),
                    "red_privada": previo.get("red_privada", RED_PRIVADA_POR_OMISION)}
    salida("\n  1) LOCAL: solo la red del negocio (Wi-Fi/cable del local). Todo permitido. Lo más simple y seguro.")
    salida("  2) RED PRIVADA: además acepta la VPN; desde ella solo se cotiza y se mueve inventario (sin ventas).")
    while True:
        op = _preguntar(entrada, salida, "Modo", "1" if previo.get("modo", "local") == "local" else "2")
        if op in ("1", "2"):
            break
        salida("  Escribe 1 o 2.")
    modo = MODOS[int(op) - 1]
    puerto = int(previo.get("puerto", PUERTO_POR_OMISION))
    red = previo.get("red_privada", RED_PRIVADA_POR_OMISION)
    if modo == "red-privada":
        while True:
            red = _preguntar(entrada, salida, "Rango de la VPN (Tailscale: 100.64.0.0/10)", red)
            try:
                redes_privadas(red)
                break
            except ValueError:
                salida("  Ese rango no es válido. Ejemplo: 100.64.0.0/10")
        escuchar = "0.0.0.0"
    else:
        escuchar = _preguntar(entrada, salida, "Dirección de esta computadora en el local", previo.get("escuchar") if _util(previo.get("escuchar")) else ip)
    return {"modo": modo, "escuchar": escuchar, "puerto": puerto, "red_privada": red}


def aplicar(eleccion: dict, *, env=ARRANQUE_ENV) -> None:
    escribir_env(env, {"TLAPALERO_MODO": eleccion["modo"], "TLAPALERO_ESCUCHAR": eleccion["escuchar"],
                       "TLAPALERO_PUERTO": eleccion["puerto"], "TLAPALERO_RED_PRIVADA": eleccion["red_privada"]})


def esperar_salud(host: str, puerto: int, segundos: int = 20) -> bool:
    destino = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            with urllib.request.urlopen(f"http://{destino}:{puerto}/salud", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def main(argv=None, entrada: Callable = input, salida: Callable = print) -> int:
    ap = argparse.ArgumentParser(prog="tlapos-iniciar", description="Inicia el servidor de la tlapalería preguntando cómo")
    ap.add_argument("--datos", default=os.environ.get("TLAPALERO_DATOS", "/var/lib/tlapalero"))
    ap.add_argument("--igual", action="store_true", help="sin preguntar: igual que la última vez")
    ap.add_argument("--env", default=ARRANQUE_ENV, help=argparse.SUPPRESS)
    ap.add_argument("--sin-servicio", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--arranque", choices=("preguntar", "automatico"),
                    help="preguntar = al encender la computadora el servidor espera a que lo inicies tú; automatico = arranca solo igual que la última vez")
    args = ap.parse_args(argv)
    root = os.geteuid() == 0 if hasattr(os, "geteuid") else True
    if not root and not args.sin_servicio:
        salida("Necesitas permisos de administrador:  sudo tlapos-iniciar")
        return 1
    if args.arranque:
        if not args.sin_servicio:
            subprocess.run(["systemctl", "enable" if args.arranque == "automatico" else "disable", SERVICIO], check=False)
        salida(f"Arranque al encender: {'automático (igual que la última vez)' if args.arranque == 'automatico' else 'manual (te preguntará con tlapos-iniciar)'}.")
        return 0
    previo = _estado.leer(args.datos)
    if args.igual and previo:
        eleccion = {"modo": previo.get("modo", "local"), "escuchar": previo.get("escuchar", ip_local()),
                    "puerto": int(previo.get("puerto", PUERTO_POR_OMISION)), "red_privada": previo.get("red_privada", RED_PRIVADA_POR_OMISION)}
    else:
        eleccion = elegir(previo, entrada, salida)
    if eleccion is None:
        salida("Cancelado: no se cambió nada.")
        return 0
    aplicar(eleccion, env=args.env)
    salida(f"\nArrancando en modo {eleccion['modo'].upper()} ({eleccion['escuchar']}:{eleccion['puerto']})…")
    if args.sin_servicio:
        return 0
    subprocess.run(["systemctl", "restart", SERVICIO], check=False)
    if esperar_salud(eleccion["escuchar"], eleccion["puerto"]):
        salida(f"✓ Servidor en marcha.  Las cajas y celulares se conectan a  http://{ip_local() if eleccion['escuchar'] == '0.0.0.0' else eleccion['escuchar']}:{eleccion['puerto']}")
        return 0
    salida("✗ El servidor no respondió. Últimas líneas del registro:")
    subprocess.run(["journalctl", "-u", SERVICIO, "-n", "15", "--no-pager"], check=False)
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
