"""Página: carteras de clientes y de proveedores (con importar y exportar)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from ...core.carteras import ETIQUETAS
from ...core.sat import REGIMENES, USOS_CFDI
from ..util import abrir_ruta, avisar, celda, confirmar, fila_seleccionada, pintar, seguro, tabla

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


class DialogoDireccion(QDialog):
    """Una dirección del cliente, con coordenadas opcionales (se ve en el mapa con el botón «Ver en el mapa»)."""

    def __init__(self, parent, actual: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Dirección del cliente")
        self.resize(460, 300)
        actual = actual or {}
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.etiqueta = QLineEdit(actual.get("etiqueta", ""))
        self.etiqueta.setPlaceholderText("Casa, obra, bodega…")
        self.direccion = QLineEdit(actual.get("direccion", ""))
        self.referencia = QLineEdit(actual.get("referencia", ""))
        self.referencia.setPlaceholderText("Entre calles, color del portón…")
        self.lat = QLineEdit("" if actual.get("lat") is None else str(actual["lat"]))
        self.lng = QLineEdit("" if actual.get("lng") is None else str(actual["lng"]))
        self.lat.setPlaceholderText("19.432608")
        self.lng.setPlaceholderText("-99.133209")
        for et, w in (("Nombre del lugar", self.etiqueta), ("Dirección", self.direccion), ("Referencia", self.referencia),
                      ("Latitud", self.lat), ("Longitud", self.lng)):
            form.addRow(et, w)
        v.addLayout(form)
        v.addWidget(QLabel("<i>Tip: en Google Maps haz clic derecho sobre el lugar y copia las coordenadas; "
                           "con ellas el botón «Ver en el mapa» abre el punto exacto.</i>"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def datos(self) -> dict:
        return dict(etiqueta=self.etiqueta.text(), direccion=self.direccion.text(), referencia=self.referencia.text(),
                    lat=self.lat.text().strip() or None, lng=self.lng.text().strip() or None)


class DialogoFichaCliente(QDialog):
    """Crédito, direcciones (hasta 3, con mapa) y subrogados de un cliente: aquí (y solo aquí) se cambia el crédito."""

    def __init__(self, parent, cartera, id_: int):
        super().__init__(parent)
        self.cartera, self.id_ = cartera, id_
        self.setWindowTitle("Crédito, direcciones y subrogados")
        self.resize(640, 520)
        v = QVBoxLayout(self)
        self.lbl = QLabel()
        v.addWidget(self.lbl)
        f = QHBoxLayout()
        f.addWidget(QLabel("Crédito:"))
        self.c_credito = QComboBox()
        for k, et in cartera.ESTADOS_CREDITO.items():
            self.c_credito.addItem(et, k)
        self.ed_nota = QLineEdit()
        self.ed_nota.setPlaceholderText("Motivo / nota del crédito")
        b = QPushButton("Guardar crédito")
        b.clicked.connect(self.guardar_credito)
        f.addWidget(self.c_credito)
        f.addWidget(self.ed_nota, 1)
        f.addWidget(b)
        v.addLayout(f)
        v.addWidget(QLabel("<b>Direcciones</b> (máximo 3)"))
        self.t_dir = tabla(["Lugar", "Dirección", "Coordenadas"])
        self.t_dir.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        v.addWidget(self.t_dir, 1)
        bd = QHBoxLayout()
        for texto, fn in (("Agregar…", self.dir_agregar), ("Editar…", self.dir_editar), ("Quitar", self.dir_quitar),
                          ("Ver en el mapa", self.dir_mapa)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            bd.addWidget(btn)
        bd.addStretch(1)
        v.addLayout(bd)
        v.addWidget(QLabel("<b>Subrogados</b> (personas a quienes se les vende en nombre del cliente)"))
        self.t_sub = tabla(["Nombre", "Teléfono", "Notas"])
        self.t_sub.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        v.addWidget(self.t_sub, 1)
        bs = QHBoxLayout()
        for texto, fn in (("Agregar…", self.sub_agregar), ("Editar nombre…", self.sub_editar), ("Quitar", self.sub_quitar)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            bs.addWidget(btn)
        bs.addStretch(1)
        v.addLayout(bs)
        cerrar = QDialogButtonBox(QDialogButtonBox.Close)
        cerrar.rejected.connect(self.accept)
        cerrar.clicked.connect(lambda *_: self.accept())
        v.addWidget(cerrar)
        self._pintar()

    def _pintar(self) -> None:
        c = self.cartera.ficha(self.id_)
        self.lbl.setText(f"<h3>{c['nombre']}</h3>")
        self.c_credito.setCurrentIndex(max(self.c_credito.findData(c["credito"]), 0))
        self.ed_nota.setText(c.get("credito_nota", ""))
        self.t_dir.setRowCount(len(c["direcciones"]))
        for i, d in enumerate(c["direcciones"]):
            coord = f"{d['lat']}, {d['lng']}" if d["lat"] is not None else "—"
            for j, valor in enumerate((d["etiqueta"], d["direccion"], coord)):
                self.t_dir.setItem(i, j, celda(valor, dato=d["id"] if j == 0 else None))
        self.t_sub.setRowCount(len(c["subrogados"]))
        for i, sub in enumerate(c["subrogados"]):
            for j, valor in enumerate((sub["nombre"], sub["telefono"], sub["notas"])):
                self.t_sub.setItem(i, j, celda(valor, dato=sub["id"] if j == 0 else None))

    @staticmethod
    def _sel(t):
        fila = fila_seleccionada(t)
        return t.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    @seguro
    def guardar_credito(self) -> None:
        self.cartera.cambiar_credito(self.id_, self.c_credito.currentData(), self.ed_nota.text())
        avisar(self, "Crédito actualizado.")

    @seguro
    def dir_agregar(self) -> None:
        d = DialogoDireccion(self)
        if d.exec() == QDialog.Accepted:
            self.cartera.agregar_direccion(self.id_, **d.datos())
            self._pintar()

    @seguro
    def dir_editar(self) -> None:
        id_ = self._sel(self.t_dir)
        if id_ is None:
            return avisar(self, "Selecciona una dirección.")
        d = DialogoDireccion(self, self.cartera.direccion(id_))
        if d.exec() == QDialog.Accepted:
            self.cartera.actualizar_direccion(id_, **d.datos())
            self._pintar()

    @seguro
    def dir_quitar(self) -> None:
        id_ = self._sel(self.t_dir)
        if id_ is not None and confirmar(self, "¿Quitar esta dirección? (las ventas ya hechas conservan su copia)"):
            self.cartera.quitar_direccion(id_)
            self._pintar()

    @seguro
    def dir_mapa(self) -> None:
        id_ = self._sel(self.t_dir)
        if id_ is None:
            return avisar(self, "Selecciona una dirección.")
        import webbrowser
        webbrowser.open(self.cartera.direccion(id_)["mapa"])

    @seguro
    def sub_agregar(self) -> None:
        nombre, ok = QInputDialog.getText(self, "Subrogado nuevo", "Nombre:")
        if ok and nombre.strip():
            self.cartera.agregar_subrogado(self.id_, nombre)
            self._pintar()

    @seguro
    def sub_editar(self) -> None:
        id_ = self._sel(self.t_sub)
        if id_ is None:
            return avisar(self, "Selecciona un subrogado.")
        nombre, ok = QInputDialog.getText(self, "Editar subrogado", "Nombre:", text=self.cartera.subrogado(id_)["nombre"])
        if ok and nombre.strip():
            self.cartera.actualizar_subrogado(id_, nombre=nombre)
            self._pintar()

    @seguro
    def sub_quitar(self) -> None:
        id_ = self._sel(self.t_sub)
        if id_ is not None and confirmar(self, "¿Quitar este subrogado?"):
            self.cartera.quitar_subrogado(id_)
            self._pintar()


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
        self._con_credito = hasattr(cartera, "ESTADOS_CREDITO")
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
        if hasattr(cartera, "ESTADOS_CREDITO"):
            bf = QPushButton("Crédito, direcciones y subrogados…")
            bf.clicked.connect(self.ficha)
            b.addWidget(bf)
        b.addStretch(1)
        v.addLayout(b)
        self.refrescar()

    def refrescar(self) -> None:
        filas = self.cartera.listar(self.ed_buscar.text(), self.chk_inactivos.isChecked())
        self.t.setRowCount(len(filas))
        for i, r in enumerate(filas):
            celdas = [celda(r["id"], dato=r["id"]), celda(r["nombre"]), celda(r["rfc"]), celda(r["telefono"]),
                      celda(r["email"]), celda(("" if r["activo"] else "INACTIVO") if not self._con_credito else
                                                       ("INACTIVO · " if not r["activo"] else "") + "crédito: " + self.cartera.ESTADOS_CREDITO.get(r.get("credito", ""), "—"))]
            for j, c in enumerate(celdas):
                if not r["activo"]:
                    pintar(c, "tenue")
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
    def ficha(self) -> None:
        id_ = self._id()
        if id_ is None:
            return avisar(self, "Selecciona un cliente de la tabla.")
        DialogoFichaCliente(self, self.cartera, id_).exec()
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
