"""Arranque: ``python -m tlapalero.servidor --datos /var/lib/tlapalero --escuchar 100.x.y.z``"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from ..app import Aplicacion
from .web import MODOS, RED_PRIVADA_POR_OMISION, comprobar_arranque, crear_app, redes_privadas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tlapalero.servidor", description="Servidor de la tlapalería")
    ap.add_argument("--datos", default=os.environ.get("TLAPALERO_DATOS"), help="carpeta de datos")
    ap.add_argument("--escuchar", default=os.environ.get("TLAPALERO_ESCUCHAR", "127.0.0.1"),
                    help="dirección donde atiende (por defecto solo esta computadora; usa la de tu red privada)")
    ap.add_argument("--puerto", type=int, default=int(os.environ.get("TLAPALERO_PUERTO", "8765")))
    ap.add_argument("--respaldos", default=os.environ.get("TLAPALERO_RESPALDOS"), help="carpeta de respaldos (para /estado)")
    ap.add_argument("--permitir-todas-las-interfaces", action="store_true")
    ap.add_argument("--modo", choices=MODOS, default=os.environ.get("TLAPALERO_MODO", "local"),
                    help="local = solo la red del negocio (todo permitido); red-privada = además acepta la VPN, pero desde ella "
                         "solo se puede cotizar y mover inventario (sin ventas)")
    ap.add_argument("--red-privada", default=os.environ.get("TLAPALERO_RED_PRIVADA", RED_PRIVADA_POR_OMISION),
                    help="red(es) de la VPN separadas por coma (Tailscale: 100.64.0.0/10; WireGuard: la tuya, p. ej. 10.8.0.0/24)")
    args = ap.parse_args(argv)
    try:
        redes_privadas(args.red_privada)
    except ValueError as e:
        print(f"✗ --red-privada no es válida ({e}). Ejemplo: 100.64.0.0/10", file=sys.stderr)
        return 2
    app = Aplicacion.abrir(args.datos)
    problemas = comprobar_arranque(app, args.escuchar, args.permitir_todas_las_interfaces, args.modo)
    if problemas:
        print("✗ El servidor NO arranca así:", file=sys.stderr)
        for p in problemas:
            print(f"  • {p}", file=sys.stderr)
        app.cerrar()
        return 2
    import uvicorn
    api = crear_app(app, carpeta_respaldos=Path(args.respaldos) if args.respaldos else None, cerrar_al_apagar=True,
                    modo=args.modo, red_privada=args.red_privada)
    print(f"Servidor de la tlapalería escuchando en http://{args.escuchar}:{args.puerto}  (datos: {app.rutas.datos})")
    print("Modo LOCAL: solo atiende la red del negocio." if args.modo == "local" else
          f"Modo RED PRIVADA: la red del negocio con todo permitido; la VPN ({args.red_privada}) solo cotiza y mueve inventario.")
    uvicorn.run(api, host=args.escuchar, port=args.puerto, log_level="info", proxy_headers=False, server_header=False,
                timeout_graceful_shutdown=5)      # un cliente que desaparece no debe frenar el apagado/reinicio
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
