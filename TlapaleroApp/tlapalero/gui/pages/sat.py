"""Página: claves SAT sugeridas por material y ajustes del usuario."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QInputDialog, QLabel, QPushButton, QVBoxLayout, QWidget)

from ...core import sat
from ..util import avisar, celda, confirmar, fila_seleccionada, seguro, tabla

COLOR = {"alta": None, "media": QColor("#fff8e1"), "baja": QColor("#fde0dc")}


class PaginaSAT(QWidget):
    titulo = "Claves SAT"

    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<h2>Claves SAT para facturar</h2>"))
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        v.addWidget(self.lbl)
        self.t = tabla(["Mat.", "Material", "Tubo", "Codo", "Accesorio", "Revisar", "Tu ajuste"])
        h = self.t.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for col, ancho in ((0, 50), (2, 150), (3, 150), (4, 150), (5, 70), (6, 100)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            self.t.setColumnWidth(col, ancho)
        self.t.itemDoubleClicked.connect(lambda _i: self.ajustar_material())
        v.addWidget(self.t, 1)
        b = QHBoxLayout()
        for texto, fn in (("Ajustar clave del material…", self.ajustar_material), ("Ajustar clave de un producto…", self.ajustar_producto),
                          ("Ver clave de un producto…", self.ver_producto), ("Quitar ajuste…", self.quitar)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        v.addWidget(QLabel(f"<i>Catálogos de trabajo verificados el {sat.VERIFICADO} (no oficiales). <b>Alta</b>: clave comprobada y exacta · "
                           "<b>Media</b>: comprobada, pero es la clase más cercana · <b>Baja</b>: no comprobada en el catálogo (la usan "
                           "distribuidores). Valida con tu contador o tu aplicación de facturación antes de timbrar.</i>"))
        self.refrescar()

    def refrescar(self) -> None:
        filas = self.app.sat.resumen_por_material()
        self.t.setRowCount(len(filas))
        for i, f in enumerate(filas):
            celdas = [celda(f["material"], dato=f["material"]), celda(f["nombre"]), celda(f["clave_tubo"] + f" ({f['confianza_tubo']})"),
                      celda(f["clave_codo"] + f" ({f['confianza_codo']})"),
                      celda(f["clave_accesorio"] + f" ({f['confianza_accesorio']})"), celda(f["confianza"]),
                      celda(f["ajuste_usuario"])]
            for j, c in enumerate(celdas):
                if COLOR.get(f["confianza"]):
                    c.setBackground(COLOR[f["confianza"]])
                self.t.setItem(i, j, c)
        cob = self.app.sat.cobertura()
        self.lbl.setText("Productos por confianza de su clave: " + " · ".join(f"<b>{k}</b>: {n}" for k, n in sorted(cob.items()))
                         + ".  Doble clic en un material para ajustar su clave.")

    def _material(self):
        fila = fila_seleccionada(self.t)
        return self.t.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    @seguro
    def ajustar_material(self) -> None:
        m = self._material()
        if not m:
            return avisar(self, "Selecciona un material de la tabla.")
        clave, ok = QInputDialog.getText(self, "Clave del material", f"Clave de producto o servicio (8 dígitos) para el material {m}:")
        if ok and clave.strip():
            self.app.sat.fijar("material", m, clave)
            self.refrescar()

    @seguro
    def ajustar_producto(self) -> None:
        codigo, ok = QInputDialog.getText(self, "Producto", "Código del producto (4 caracteres):")
        if not ok or not codigo.strip():
            return
        clave, ok = QInputDialog.getText(self, "Clave del producto", f"Clave de producto o servicio (8 dígitos) para {codigo.upper()}:")
        if ok and clave.strip():
            self.app.sat.fijar("producto", codigo, clave)
            self.refrescar()

    @seguro
    def ver_producto(self) -> None:
        codigo, ok = QInputDialog.getText(self, "Producto", "Código del producto (4 caracteres):")
        if ok and codigo.strip():
            k = self.app.sat.clave_para(codigo)
            avisar(self, f"{self.app.catalogo.generar_clave_mostrar(codigo.upper())}\n\nClave: {k['clave_prod_serv'] or '(sin clave)'}\n"
                         f"{k['descripcion']}\nConfianza: {k['confianza']} ({k['origen']})\nUnidad: {k['clave_unidad']} {k['unidad']}",
                   "Clave SAT")

    @seguro
    def quitar(self) -> None:
        aj = self.app.sat.ajustes()
        if not aj:
            return avisar(self, "No hay ajustes que quitar.")
        opciones = [f"{a['alcance']} {a['ref']} → {a['clave']}" for a in aj]
        eleccion, ok = QInputDialog.getItem(self, "Quitar ajuste", "Ajuste:", opciones, 0, False)
        if ok and confirmar(self, f"¿Quitar «{eleccion}»? Volverá la clave sugerida."):
            a = aj[opciones.index(eleccion)]
            self.app.sat.quitar(a["alcance"], a["ref"])
            self.refrescar()
