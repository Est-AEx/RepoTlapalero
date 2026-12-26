"""Arranque: ``python -m tlapalero.servidor --datos /var/lib/tlapalero --escuchar 100.x.y.z``"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from ..app import Aplicacion
from .web import comprobar_arranque, crear_app


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tlapalero.servidor", description="Servidor de la tlapalería")
    ap.add_argument("--datos", default=os.environ.get("TLAPALERO_DATOS"), help="carpeta de datos")
    ap.add_argument("--escuchar", default=os.environ.get("TLAPALERO_ESCUCHAR", "127.0.0.1"),
                    help="dirección donde atiende (por defecto solo esta computadora; usa la de tu red privada)")
    ap.add_argument("--puerto", type=int, default=int(os.environ.get("TLAPALERO_PUERTO", "8765")))
    ap.add_argument("--respaldos", default=os.environ.get("TLAPALERO_RESPALDOS"), help="carpeta de respaldos (para /estado)")
    ap.add_argument("--permitir-todas-las-interfaces", action="store_true")
    args = ap.parse_args(argv)
    app = Aplicacion.abrir(args.datos)
    problemas = comprobar_arranque(app, args.escuchar, args.permitir_todas_las_interfaces)
    if problemas:
        print("✗ El servidor NO arranca así:", file=sys.stderr)
        for p in problemas:
            print(f"  • {p}", file=sys.stderr)
        app.cerrar()
        return 2
    import uvicorn
    api = crear_app(app, carpeta_respaldos=Path(args.respaldos) if args.respaldos else None, cerrar_al_apagar=True)
    print(f"Servidor de la tlapalería escuchando en http://{args.escuchar}:{args.puerto}  (datos: {app.rutas.datos})")
    uvicorn.run(api, host=args.escuchar, port=args.puerto, log_level="info", proxy_headers=False, server_header=False,
                timeout_graceful_shutdown=5)      # un cliente que desaparece no debe frenar el apagado/reinicio
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
