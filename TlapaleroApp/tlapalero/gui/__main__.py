"""Uso:  python -m tlapalero.gui  [--datos RUTA]"""
from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tlapalero-gui", description="Catálogo de la tlapalería (interfaz gráfica)")
    ap.add_argument("--datos", help="Carpeta de datos (por defecto TlapaleroApp/data o $TLAPALERO_DATOS)")
    args = ap.parse_args(argv)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("Falta PySide6. Instálalo con:  pip install -r requirements-gui.txt")
        return 1
    from ..app import Aplicacion
    from .main_window import VentanaPrincipal

    qt = QApplication(sys.argv[:1])
    qt.setStyle("Fusion")
    from PySide6.QtWidgets import QDialog
    from .pages.usuarios import DialogoLogin

    app = Aplicacion.abrir(args.datos)
    try:
        while True:                                   # se repite mientras el usuario cierre sesión para entrar con otra cuenta
            if app.usuarios.requiere_login and app.sesion is None:
                if DialogoLogin(None, app).exec() != QDialog.Accepted:
                    return 0
            ventana = VentanaPrincipal(app)
            ventana.show()
            qt.exec()
            if not ventana.reiniciar:
                return 0
    finally:
        app.cerrar()


if __name__ == "__main__":
    sys.exit(main())
