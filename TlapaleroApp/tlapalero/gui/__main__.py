"""Uso:  python -m tlapalero.gui  [--datos RUTA]"""
from __future__ import annotations

import argparse
import os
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
    ap.add_argument("--servidor", help="Trabajar conectado a este servidor (por ejemplo 192.168.1.4); se recuerda para la próxima vez")
    ap.add_argument("--local", action="store_true", help="Trabajar solo con los datos de esta computadora; se recuerda")
    ap.add_argument("--cambiar-conexion", action="store_true", help="Volver a preguntar cómo trabajar (servidor o local)")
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
    from . import apariencia, conexion
    from ..core.remoto import conectar
    from ..paths import resolver_rutas

    datos = resolver_rutas(args.datos).asegurar().datos
    conf = conexion.leer(datos)
    if args.servidor:
        conf = {"modo": "servidor", "servidor": args.servidor}
        conexion.guardar(datos, conf)
    elif args.local:
        conf = {"modo": "local"}
        conexion.guardar(datos, conf)
    cambiar = args.cambiar_conexion or conf is None and not os.environ.get("TLAPALERO_SIN_PREGUNTAR")
    while True:                                       # se repite mientras el usuario cierre sesión o cambie de conexión
        if cambiar:
            d = conexion.DialogoConexion(None, conf)
            if d.exec() != QDialog.Accepted:
                return 0
            conf = d.resultado()
            conexion.guardar(datos, conf)
            cambiar = False
        conf = conf or {"modo": "local"}
        try:
            app = conectar(conf["servidor"], args.datos) if conf["modo"] == "servidor" else Aplicacion.abrir(args.datos)
        except Exception as e:  # noqa: BLE001 - una dirección mala no debe cerrar el programa sin explicar
            from .util import avisar
            avisar(None, f"No se pudo abrir la conexión: {e}")
            cambiar = True
            continue
        apariencia.aplicar(qt, app.prefs)             # el inicio de sesión ya sale con el tema elegido
        try:
            while True:
                if app.usuarios.requiere_login and app.sesion is None:
                    dlg = DialogoLogin(None, app)
                    if dlg.exec() != QDialog.Accepted:
                        if dlg.cambiar_conexion:
                            cambiar = True
                            break
                        return 0
                ventana = VentanaPrincipal(app)
                ventana.show()
                qt.exec()
                if not ventana.reiniciar:
                    return 0
        finally:
            app.cerrar()
        if not cambiar:
            return 0


if __name__ == "__main__":
    sys.exit(main())
