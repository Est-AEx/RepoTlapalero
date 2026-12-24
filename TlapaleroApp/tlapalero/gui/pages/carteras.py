"""Página: carteras de clientes y de proveedores (con importar y exportar)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from ...core.carteras import ETIQUETAS
from ...core.sat import REGIMENES, USOS_CFDI
from ..util import abrir_ruta, avisar, celda, confirmar, fila_seleccionada, seguro, tabla

class CampoCatalogo(QComboBox):
    """Lista editable del catálogo del SAT (régimen / uso de CFDI): muestra «clave — descripción», entrega la clave."""

    def __init__(self, opciones: dict, actual: str = ""):
        super().__init__()
        self.setEditable(True)
        self.addItem("", "")
        for k, desc in opciones.items():
            self.addItem(f"{k} — {desc}", k)
        self.setText(actual)

    def text(self) -> str:
        t = self.currentText().strip()
        i = self.findText(t)
        if i >= 0:                                   # eligió «clave — descripción» de la lista
            return self.itemData(i) or ""
        return t.split()[0].upper() if t else ""     # escribió la clave a mano

    def setText(self, valor: str) -> None:
        i = self.findData((valor or "").strip().upper())
        if i >= 0:
            self.setCurrentIndex(i)
        else:
            self.setEditText(valor or "")


PISTAS = {"regimen_fiscal": "Clave del SAT, p. ej. 612", "uso_cfdi": "Clave del SAT, p. ej. G03",
          "cp_fiscal": "5 dígitos", "rfc": "12 o 13 caracteres"}
FILTRO = "Tablas (*.xlsx *.csv *.json)"


class DialogoRegistro(QDialog):
    """Alta o edición de un cliente o proveedor (el formulario sale de los campos de la cartera)."""

    def __init__(self, parent, cartera, actual: dict | None = None):
        super().__init__(parent)
        self.cartera = cartera
        self.setWindowTitle(("Editar " if actual else "Nuevo ") + cartera.etiqueta.lower().rstrip("s"))
        self.resize(520, 120 + 34 * len(cartera.campos))
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.campos: dict[str, QWidget] = {}
        for c in cartera.campos:
            if cartera.tabla == "clientes" and c == "regimen_fiscal":
                e = CampoCatalogo({k: v[0] for k, v in REGIMENES.items()}, (actual or {}).get(c, ""))
            elif cartera.tabla == "clientes" and c == "uso_cfdi":
                e = CampoCatalogo(USOS_CFDI, (actual or {}).get(c, ""))
            else:
                e = QLineEdit((actual or {}).get(c, ""))
            if c in PISTAS and isinstance(e, QLineEdit):
                e.setPlaceholderText(PISTAS[c])
            self.campos[c] = e
            form.addRow(ETIQUETAS.get(c, c) + ":", e)
        v.addLayout(form)
        if cartera.tabla == "clientes":
            v.addWidget(QLabel("<i>Para facturar se necesitan RFC, razón social y código postal fiscal "
                               "(y conviene el régimen y el uso de CFDI).</i>"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def datos(self) -> dict:
        return {c: e.text() for c, e in self.campos.items()}

    def _ok(self) -> None:
        try:                                                  # valida aquí para no cerrar el diálogo si hay un error
            self.cartera._limpiar(self.datos())
        except ValueError as e:
            return avisar(self, str(e), "Revisa los datos")
        self.accept()


class CarteraWidget(QWidget):
    def __init__(self, cartera, al_cambiar=None):
        super().__init__()
        self.cartera, self.al_cambiar = cartera, al_cambiar
        v = QVBoxLayout(self)
        f = QHBoxLayout()
        self.ed_buscar = QLineEdit()
        self.ed_buscar.setPlaceholderText("Buscar por nombre, RFC, teléfono o correo…")
        self.ed_buscar.textChanged.connect(lambda *_: self.refrescar())
        self.chk_inactivos = QCheckBox("Incluir inactivos")
        self.chk_inactivos.toggled.connect(lambda *_: self.refrescar())
        f.addWidget(self.ed_buscar, 1)
        f.addWidget(self.chk_inactivos)
        v.addLayout(f)
        self.t = tabla(["ID", "Nombre", "RFC", "Teléfono", "Correo", "Estado"])
        h = self.t.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(4, QHeaderView.Stretch)
        for col, ancho in ((0, 50), (2, 140), (3, 120), (5, 80)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            self.t.setColumnWidth(col, ancho)
        self.t.itemDoubleClicked.connect(lambda _i: self.editar())
        v.addWidget(self.t, 1)
        self.lbl = QLabel()
        v.addWidget(self.lbl)
        b = QHBoxLayout()
        for texto, fn, prim in (("Nuevo…", self.nuevo, True), ("Editar…", self.editar, False),
                                ("Desactivar / reactivar", self.alternar, False), ("Importar…", self.importar, False),
                                ("Exportar…", self.exportar, False)):
            btn = QPushButton(texto)
            if prim:
                btn.setObjectName("primario")
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        self.refrescar()

    def refrescar(self) -> None:
        filas = self.cartera.listar(self.ed_buscar.text(), self.chk_inactivos.isChecked())
        self.t.setRowCount(len(filas))
        for i, r in enumerate(filas):
            celdas = [celda(r["id"], dato=r["id"]), celda(r["nombre"]), celda(r["rfc"]), celda(r["telefono"]),
                      celda(r["email"]), celda("" if r["activo"] else "INACTIVO")]
            for j, c in enumerate(celdas):
                if not r["activo"]:
                    c.setForeground(QColor("#999999"))
                self.t.setItem(i, j, c)
        self.lbl.setText(f"{self.cartera.contar()} activo(s)")

    def _id(self):
        fila = fila_seleccionada(self.t)
        return self.t.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    def _cambio(self) -> None:
        self.refrescar()
        if self.al_cambiar:
            self.al_cambiar()

    @seguro
    def nuevo(self) -> None:
        d = DialogoRegistro(self, self.cartera)
        if d.exec() == QDialog.Accepted:
            self.cartera.crear(**d.datos())
            self._cambio()

    @seguro
    def editar(self) -> None:
        id_ = self._id()
        if id_ is None:
            return avisar(self, "Selecciona un registro de la tabla.")
        d = DialogoRegistro(self, self.cartera, self.cartera.obtener(id_))
        if d.exec() == QDialog.Accepted:
            self.cartera.actualizar(id_, **d.datos())
            self._cambio()

    @seguro
    def alternar(self) -> None:
        id_ = self._id()
        if id_ is None:
            return avisar(self, "Selecciona un registro de la tabla.")
        r = self.cartera.obtener(id_)
        if confirmar(self, f"¿{'Desactivar' if r['activo'] else 'Reactivar'} a {r['nombre']}?"):
            self.cartera.activar(id_, not r["activo"])
            self._cambio()

    @seguro
    def importar(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, f"Importar {self.cartera.etiqueta.lower()}", "", FILTRO)
        if not ruta:
            return
        r = self.cartera.importar(ruta, simular=True)
        errores = "\n".join(f"  fila {f}: {m}" for f, m in r.errores[:12])
        texto = r.texto + (f"\n\nErrores (esas filas se omiten):\n{errores}" if errores else "")
        if not (r.creados or r.actualizados):
            return avisar(self, texto, "Nada que importar")
        if confirmar(self, texto + "\n\n¿Aplicar la importación?", "Importar"):
            self.cartera.importar(ruta)
            self._cambio()

    @seguro
    def exportar(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(self, f"Exportar {self.cartera.etiqueta.lower()}",
                                              f"{self.cartera.tabla}.xlsx", "Excel (*.xlsx);;CSV (*.csv);;JSON (*.json)")
        if ruta:
            n = self.cartera.exportar(ruta, self.chk_inactivos.isChecked())
            if confirmar(self, f"{n} registros exportados. ¿Abrir el archivo?"):
                abrir_ruta(ruta)


class PaginaCarteras(QWidget):
    titulo = "Carteras"

    def __init__(self, app):
        super().__init__()
        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Carteras</h2>"))
        self.pestanas = QTabWidget()
        self.clientes = CarteraWidget(app.clientes)
        self.proveedores = CarteraWidget(app.proveedores)
        self.pestanas.addTab(self.clientes, "Clientes")
        self.pestanas.addTab(self.proveedores, "Proveedores")
        raiz.addWidget(self.pestanas, 1)

    def refrescar(self) -> None:
        self.clientes.refrescar()
        self.proveedores.refrescar()
