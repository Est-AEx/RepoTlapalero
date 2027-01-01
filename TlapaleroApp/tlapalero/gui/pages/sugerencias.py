"""Pestaña «Sugerencias de stock»: mínimo y «gran venta» calculados con las ventas reales. Nada cambia hasta que aceptes."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QComboBox, QLabel,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from ...core.reposicion import SERVICIOS
from ..util import DERECHA, avisar, celda, confirmar, fila_seleccionada, pintar, seguro, tabla

ESTADOS = {"subir": "subir mínimo", "bajar": "bajar mínimo", "igual": "ya está así", "sin_datos": "sin datos suficientes"}


class DialogoAjustesReposicion(QDialog):
    def __init__(self, parent, ajustes: dict):
        super().__init__(parent)
        self.setWindowTitle("Ajustes de las sugerencias")
        f = QFormLayout(self)
        self.servicio = QComboBox()
        for s in SERVICIOS:
            self.servicio.addItem(f"{int(s * 100)} %  (de cada 100 veces que alguien pida, tendrás para {int(s * 100)})", s)
        self.servicio.setCurrentIndex(max(self.servicio.findData(ajustes["servicio"]), 0))
        self.tope = QDoubleSpinBox()
        self.tope.setRange(0, 10_000_000)
        self.tope.setDecimals(0)
        self.tope.setPrefix("$ ")
        self.tope.setSpecialValueText("Sin tope")
        self.tope.setValue(ajustes["tope_dinero"])
        self.entrega = QSpinBox()
        self.entrega.setRange(1, 120)
        self.entrega.setSuffix(" días")
        self.entrega.setValue(ajustes["entrega_dias"])
        f.addRow("Nivel de servicio", self.servicio)
        f.addRow("Tope de dinero por producto (en mercancía)", self.tope)
        f.addRow("Días de entrega si aún no hay datos del proveedor", self.entrega)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        f.addRow(b)

    def valores(self):
        return self.servicio.currentData(), self.tope.value(), self.entrega.value()


class TabSugerencias(QWidget):
    def __init__(self, app, al_cambiar):
        super().__init__()
        self.app = app
        self.al_cambiar = al_cambiar
        self.filas: list[dict] = []
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<i>Se calcula con tus ventas reales (más peso a lo reciente, sin contar los días que estuvo agotado). "
                           "No cambia nada hasta que aceptes. Se recalcula cada vez que abres esta pestaña.</i>"))
        top = QHBoxLayout()
        self.chk_cambios = QCheckBox("Solo los que cambian")
        self.chk_cambios.setChecked(True)
        self.chk_cambios.toggled.connect(lambda _x: self.refrescar())
        top.addWidget(self.chk_cambios)
        self.lbl = QLabel()
        top.addWidget(self.lbl, 1)
        v.addLayout(top)
        self.t = tabla(["Código", "Producto", "Existencia", "Mín. actual", "Mín. sugerido", "Gran venta", "Venta/sem.", "Entrega",
                        "Confianza", "Qué hacer"])
        self.t.setColumnWidth(0, 80)
        self.t.setColumnWidth(1, 300)
        self.t.itemSelectionChanged.connect(self._mostrar_razon)
        v.addWidget(self.t, 1)
        self.razon = QLabel()
        self.razon.setWordWrap(True)
        v.addWidget(self.razon)
        b = QHBoxLayout()
        for texto, fn in (("Aceptar la seleccionada", self.aceptar_una), ("Aceptar todas (confianza media o alta)", self.aceptar_buenas),
                          ("Aceptar todas…", self.aceptar_todas), ("Ajustes…", self.ajustes)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)

    def refrescar(self) -> None:
        self.filas = self.app.reposicion.sugerencias(solo_cambios=self.chk_cambios.isChecked())
        self.t.setRowCount(len(self.filas))
        for i, r in enumerate(self.filas):
            sug = r["minimo_sugerido"]
            celdas = [celda(r["codigo"], dato=r["codigo"]), celda(r["descripcion"]), celda(r["existencia"], DERECHA),
                      celda(f"{r['minimo_actual']}{'*' if r['minimo_propio'] else ''}", DERECHA),
                      celda("—" if sug is None else sug, DERECHA), celda("—" if r["gran_venta"] is None else r["gran_venta"], DERECHA),
                      celda(f"{r['demanda_semanal']:.1f}" if sug is not None else "—", DERECHA),
                      celda(f"{r['entrega_dias']} d" if r["entrega_dias"] else "—", DERECHA), celda(r["confianza"]),
                      celda(ESTADOS[r["estado"]])]
            for j, c in enumerate(celdas):
                if r["estado"] == "subir":
                    pintar(c, "bajo")
                elif r["estado"] in ("igual", "sin_datos"):
                    pintar(c, "tenue")
                self.t.setItem(i, j, c)
        n = sum(1 for r in self.filas if r["estado"] in ("subir", "bajar"))
        self.lbl.setText(f"<b>{n}</b> sugerencia(s) por revisar")
        self.razon.setText("")

    def _fila(self):
        i = fila_seleccionada(self.t)
        return self.filas[i] if i is not None and i < len(self.filas) else None

    def _mostrar_razon(self) -> None:
        r = self._fila()
        self.razon.setText(r["razon"] if r else "")

    @seguro
    def aceptar_una(self) -> None:
        r = self._fila()
        if r is None:
            return avisar(self, "Elige una fila de la tabla.")
        if r["estado"] not in ("subir", "bajar"):
            return avisar(self, "Este producto no tiene nada que cambiar.")
        self.app.reposicion.aceptar([r["codigo"]])
        self.al_cambiar()

    @seguro
    def aceptar_buenas(self) -> None:
        self._aceptar("media")

    @seguro
    def aceptar_todas(self) -> None:
        self._aceptar(None)

    def _aceptar(self, confianza) -> None:
        n = sum(1 for r in self.filas if r["estado"] in ("subir", "bajar")
                and (confianza is None or r["confianza"] in ("media", "alta")))
        if not n:
            return avisar(self, "No hay sugerencias que aceptar.")
        if confirmar(self, f"Se cambiarán el mínimo y la gran venta de {n} producto(s). ¿Continuar?"):
            self.app.reposicion.aceptar(solo_confianza=confianza)
            self.al_cambiar()

    @seguro
    def ajustes(self) -> None:
        d = DialogoAjustesReposicion(self, self.app.reposicion.ajustes())
        if d.exec():
            self.app.reposicion.fijar_ajustes(*d.valores())
            self.refrescar()
