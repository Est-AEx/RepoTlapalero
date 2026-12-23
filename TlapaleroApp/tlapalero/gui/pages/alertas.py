"""La «ventanita» de alerta de inventario (se usa al vender y al ajustar existencias)."""
from __future__ import annotations

from typing import Iterable

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QVBoxLayout

from ..util import DERECHA, celda, tabla


class DialogoAlertas(QDialog):
    """Lista los productos que quedaron agotados o por agotarse y avisa que ya están en la lista de pedidos."""

    def __init__(self, parent, alertas: Iterable, titulo: str = "Inventario bajo"):
        super().__init__(parent)
        self.alertas = list(alertas)
        self.ver_pedidos = False
        self.setWindowTitle(titulo)
        self.resize(720, 340)
        v = QVBoxLayout(self)
        n = len(self.alertas)
        v.addWidget(QLabel(f"<h3>⚠ {n} producto{'s' if n != 1 else ''} "
                           f"{'necesitan' if n != 1 else 'necesita'} reposición</h3>"
                           "<p>Ya se agregaron a la <b>lista de pedidos</b>.</p>"))
        self.t = tabla(["Código", "Producto", "Existencia", "Mínimo", "Estado", "Pedir"])
        h = self.t.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for col, ancho in ((0, 70), (2, 85), (3, 70), (4, 105), (5, 60)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            self.t.setColumnWidth(col, ancho)
        self.t.setRowCount(n)
        for i, a in enumerate(self.alertas):
            estado = "AGOTADO" if a.nivel == "agotado" else "por agotarse"
            fila = [celda(a.codigo), celda(a.descripcion), celda(a.existencia, DERECHA), celda(a.minimo, DERECHA),
                    celda(estado), celda(a.cantidad_sugerida, DERECHA)]
            color = QColor("#f8d7da") if a.nivel == "agotado" else QColor("#fff3cd")
            for j, c in enumerate(fila):
                c.setBackground(color)
                self.t.setItem(i, j, c)
        v.addWidget(self.t, 1)
        b = QHBoxLayout()
        b.addStretch(1)
        ver = QPushButton("Ver lista de pedidos")
        ver.clicked.connect(self._ver)
        ok = QPushButton("Entendido")
        ok.setObjectName("primario")
        ok.clicked.connect(self.accept)
        b.addWidget(ver)
        b.addWidget(ok)
        v.addLayout(b)

    def _ver(self) -> None:
        self.ver_pedidos = True
        self.accept()


def mostrar_alertas(parent, alertas, titulo: str = "Inventario bajo") -> None:
    """Muestra la ventanita si hay alertas; si el usuario lo pide, salta a la lista de pedidos."""
    alertas = list(alertas)
    if not alertas:
        return
    d = DialogoAlertas(parent, alertas, titulo)
    d.exec()
    if d.ver_pedidos:
        ventana = parent.window()
        if hasattr(ventana, "ir_a"):
            ventana.ir_a("Inventario", "pedidos")
