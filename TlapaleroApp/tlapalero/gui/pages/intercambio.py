"""Página: exportar e importar todo en un paquete .zip."""
from __future__ import annotations

from datetime import date

from PySide6.QtWidgets import QCheckBox, QFileDialog, QGroupBox, QLabel, QPushButton, QVBoxLayout, QWidget

from ...core.intercambio import SECCIONES
from ..util import abrir_ruta, avisar, confirmar, seguro

DESCRIPCION = {"config": "Catálogo (materiales, subtipos, medidas, restricciones…)", "precios": "Precios",
               "inventario": "Existencias y mínimos", "pedidos": "Lista de pedidos", "clientes": "Cartera de clientes",
               "proveedores": "Cartera de proveedores", "codigos_externos": "Biblioteca de códigos de barras externos",
               "negocio": "Datos del negocio, IVA y ticket",
               "ventas": "Ventas (solo se importan en una base sin ventas)"}


class PaginaIntercambio(QWidget):
    titulo = "Intercambio"

    def __init__(self, app):
        super().__init__()
        self.app = app
        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Exportar e importar todo</h2>"
                              "<p>Un solo archivo <b>.zip</b> con lo que elijas: sirve de respaldo, para pasar tus datos a otra "
                              "computadora o para tener varias copias. Antes de importar se guarda solo un respaldo del estado actual.</p>"))
        caja = QGroupBox("Qué incluir")
        v = QVBoxLayout(caja)
        self.checks: dict[str, QCheckBox] = {}
        for s in SECCIONES:
            c = QCheckBox(DESCRIPCION[s])
            c.setChecked(True)
            self.checks[s] = c
            v.addWidget(c)
        raiz.addWidget(caja)
        b1 = QPushButton("Exportar paquete…")
        b1.setObjectName("primario")
        b1.clicked.connect(self.exportar)
        b2 = QPushButton("Importar paquete…")
        b2.clicked.connect(self.importar)
        raiz.addWidget(b1)
        raiz.addWidget(b2)
        raiz.addWidget(QLabel("<i>Al importar se muestra primero qué cambiaría y tú decides si aplicarlo. "
                              "Se aplican solo las secciones marcadas arriba.</i>"))
        raiz.addStretch(1)

    def _marcadas(self) -> list[str]:
        return [s for s, c in self.checks.items() if c.isChecked()]

    @seguro
    def exportar(self) -> None:
        if not self._marcadas():
            return avisar(self, "Marca al menos una sección.")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar paquete", str(self.app.rutas.salidas / f"paquete_{date.today():%Y%m%d}.zip"),
                                              "Paquete (*.zip)")
        if ruta:
            m = self.app.intercambio.exportar(ruta, self._marcadas())
            if confirmar(self, "Paquete creado (" + ", ".join(f"{k}: {v}" for k, v in m["secciones"].items()) + ").\n¿Abrirlo?"):
                abrir_ruta(ruta)

    @seguro
    def importar(self) -> None:
        if not self._marcadas():
            return avisar(self, "Marca al menos una sección.")
        ruta, _ = QFileDialog.getOpenFileName(self, "Elegir paquete", "", "Paquete (*.zip)")
        if not ruta:
            return
        previo = self.app.intercambio.importar(ruta, self._marcadas(), simular=True)
        texto = "\n".join(f"• {k}: {v}" for k, v in previo.items())
        if not confirmar(self, f"Esto es lo que pasaría:\n\n{texto}\n\n¿Aplicar la importación?", "Importar paquete"):
            return
        res = self.app.intercambio.importar(ruta, self._marcadas())
        respaldo = res.pop("_respaldo", "")
        avisar(self, "Importación terminada:\n\n" + "\n".join(f"• {k}: {v}" for k, v in res.items())
               + (f"\n\nRespaldo previo: {respaldo}" if respaldo else ""))
        ventana = self.window()
        if hasattr(ventana, "refrescar_todo"):
            ventana.refrescar_todo()
