"""Entrada de las TERMINALES por SSH (la ejecuta ``tlapos-consola`` en el servidor, nunca el usuario a mano).

Decide, según desde dónde llega la conexión y el modo del servidor, si se deja pasar y con qué límites:

    origen local (red del negocio)         → consola completa
    origen VPN y modo ``red-privada``      → consola limitada (consultar, cotizar, inventario)
    origen VPN y modo ``local``            → rechazada: el servidor está en modo local
    cualquier otro origen                  → rechazada
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

CFG = Path(os.environ.get("TLAPALERO_CFG", "/etc/tlapalero"))


def modo_y_red(cfg: Path = CFG) -> tuple[str, str]:
    """Modo y rango de VPN vigentes: lo último que se eligió con ``tlapos-iniciar`` (arranque.env) manda sobre servidor.env."""
    from ..servidor.iniciar import leer_env
    from ..servidor.web import RED_PRIVADA_POR_OMISION
    d = {**leer_env(cfg / "servidor.env"), **leer_env(cfg / "arranque.env")}
    return d.get("TLAPALERO_MODO", "local"), d.get("TLAPALERO_RED_PRIVADA", RED_PRIVADA_POR_OMISION)


def decidir(ip_cliente: str | None, modo: str, red_privada: str) -> tuple[str, str]:
    """Devuelve ``(origen, mensaje_de_rechazo)``; si el mensaje está vacío, se permite el paso con ese origen."""
    from ..servidor.web import origen_de, redes_privadas
    if not ip_cliente:                                   # sin SSH: es el teclado de la propia computadora
        return "local", ""
    o = origen_de(ip_cliente, redes_privadas(red_privada))
    if o == "local":
        return "local", ""
    if o == "remoto" and modo == "red-privada":
        return "remoto", ""
    if o == "remoto":
        return o, ("El servidor está en MODO LOCAL: no acepta terminales por la VPN.\n"
                   "Conéctate desde la red del negocio, o pide que se inicie el servidor en modo «red privada» (tlapos-iniciar).")
    return o, f"Conexión desde {ip_cliente} no permitida (solo la red del negocio o la VPN configurada)."


def main(argv=None) -> int:
    cliente = (os.environ.get("SSH_CLIENT") or os.environ.get("SSH_CONNECTION") or "").split(" ")[0] or None
    modo, red = modo_y_red()
    origen, rechazo = decidir(cliente, modo, red)
    if rechazo:
        print(f"\n✗ {rechazo}\n", file=sys.stderr)
        return 3
    os.environ["TLAPALERO_ORIGEN"] = origen
    from .__main__ import main as consola
    return consola(argv)


if __name__ == "__main__":
    raise SystemExit(main())
