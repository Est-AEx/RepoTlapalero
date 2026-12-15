"""Tareas largas en segundo plano para que la ventana no se congele."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..app import Cancelado


class GenerarPDF(QThread):
    progreso = Signal(int, int)
    mensaje = Signal(str)
    terminado = Signal(str)
    fallo = Signal(str)
    cancelado = Signal()

    def __init__(self, app, formato: str, **opciones):
        super().__init__()
        self.app = app
        self.formato = formato
        self.opciones = opciones
        self._cancelar = False

    def cancelar(self) -> None:
        self._cancelar = True

    def run(self) -> None:
        try:
            ruta = self.app.generar_pdf(
                self.formato, **self.opciones,
                al_progreso=lambda h, t: self.progreso.emit(h, t),
                al_log=self.mensaje.emit,
                cancelado=lambda: self._cancelar)
            self.terminado.emit(str(ruta))
        except Cancelado:
            self.cancelado.emit()
        except Exception as e:  # noqa: BLE001 - se informa al usuario en pantalla
            self.fallo.emit(f"{type(e).__name__}: {e}")
