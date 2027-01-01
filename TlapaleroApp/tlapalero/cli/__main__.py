"""Uso:  python -m tlapalero.cli  [--datos RUTA]   (menú interactivo)
        python -m tlapalero.cli generar --formato normal|simplificado|lista [--materiales 7-C] [--sin-precios] [--salida ARCHIVO]
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

from ..app import Aplicacion
from .menus import MenuPrincipal


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tlapalero-consola", description="Catálogo de la tlapalería (consola)")
    ap.add_argument("--datos", help="Carpeta de datos (por defecto TlapaleroApp/data o $TLAPALERO_DATOS)")
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("generar", help="Genera un PDF sin abrir el menú")
    g.add_argument("--formato", choices=["normal", "simplificado", "lista"], required=True)
    g.add_argument("--materiales", default="", help="'7-C', '0,7,A' o vacío para todos")
    g.add_argument("--sin-precios", action="store_true")
    g.add_argument("--salida")
    sub.add_parser("sembrar-root-provisional", help="Crea el usuario root provisional (solo si aún no hay usuarios)")
    sub.add_parser("restablecer-root", help="Recupera el acceso del root si olvidó su contraseña (solo desde esta computadora)")
    sub.add_parser("reiniciar-usuarios", help="EMERGENCIA: borra TODOS los usuarios (con copia previa) para volver a crear el root")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    if args.cmd in ("sembrar-root-provisional", "restablecer-root", "reiniciar-usuarios") and os.environ.get("TLAPALERO_ORIGEN", "local") != "local":
        print("✗ Esto solo se puede hacer desde la propia computadora del servidor.")
        return 1
    app = Aplicacion.abrir(args.datos)
    try:
        if args.cmd == "sembrar-root-provisional":
            from ..core.usuarios import ROOT_PROVISIONAL, ErrorAuth
            try:
                usuario = app.usuarios.sembrar_root_provisional()
            except ErrorAuth as e:
                print(f"✗ {e}")
                return 1
            print(f"✓ Usuario root provisional creado: usuario «{usuario}», contraseña «{ROOT_PROVISIONAL[1]}».\n"
                  "  ⚠ Es una contraseña PROVISIONAL y muy fácil de adivinar. Cámbiala en cuanto entres\n"
                  "    (menú 22 → Cambiar mi contraseña) y, desde luego, ANTES de poner el programa en una red o en la nube.")
            return 0
        if args.cmd == "restablecer-root":
            from .io import Consola
            from .usuarios import restablecer_root_consola
            return restablecer_root_consola(app, Consola())
        if args.cmd == "reiniciar-usuarios":
            from .io import Consola
            from .usuarios import reiniciar_usuarios_consola
            return reiniciar_usuarios_consola(app, Consola())
        if args.cmd == "generar":
            mats, etiqueta = app.catalogo.parsear_materiales(args.materiales)
            ruta = app.generar_pdf(args.formato, materiales=mats or None, etiqueta=etiqueta,
                                   mostrar_precios=not args.sin_precios, salida=args.salida)
            print(f"PDF generado: {ruta}")
            return 0
        MenuPrincipal(app).ejecutar()
        return 0
    except KeyboardInterrupt:
        print("\nHasta luego.")
        return 0
    finally:
        try:
            app.cerrar()
        except Exception:  # noqa: BLE001 - ya cerrada por el menú
            pass


if __name__ == "__main__":
    sys.exit(main())
