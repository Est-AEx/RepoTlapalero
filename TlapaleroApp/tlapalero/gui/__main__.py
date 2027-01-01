"""Uso:  python -m tlapalero.gui  [--datos RUTA]"""
from __future__ import annotations

import argparse
import sys


def _ajustar_plataforma() -> None:
    """En WSLg el selector desplegable (QComboBox) puede dejar una imagen fantasma con el modo Wayland. Si el usuario no eligió
    plataforma, se usa X11 (xcb) cuando está disponible su biblioteca. Para forzar otra: QT_QPA_PLATFORM=wayland (o xcb)."""
    import ctypes.util
    import os
    from .util import es_wsl
    if os.environ.get("QT_QPA_PLATFORM") or not es_wsl():
        return
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY") and ctypes.util.find_library("xcb-cursor"):
        os.environ["QT_QPA_PLATFORM"] = "xcb"


def _poner_icono(qt) -> None:
    """Icono de la aplicación (barra de tareas y ventanas). Si falta el archivo, simplemente no se pone."""
    try:
        from PySide6.QtGui import QIcon
        from ..paths import recurso
        qt.setWindowIcon(QIcon(str(recurso("icono.ico"))))
    except Exception:
        pass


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

    _ajustar_plataforma()
    qt = QApplication(sys.argv[:1])
    qt.setStyle("Fusion")
    _poner_icono(qt)
    from PySide6.QtWidgets import QDialog
    from .pages.usuarios import DialogoLogin

    app = Aplicacion.abrir(args.datos)
    from . import apariencia
    apariencia.aplicar(qt, app.prefs)                 # el inicio de sesión ya sale con el tema elegido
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
