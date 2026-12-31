"""Página: ver y editar precios, con cambios masivos con vista previa y deshacer."""
from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
                               QWidget)

from ..util import (DERECHA, avisar, celda, celda_existencia, confirmar, dinero, limpiar, parse_dinero, pintar, seguro, tabla)



class DialogoCambioMasivo(QDialog):
    """Pide el cambio, muestra la vista previa y solo aplica si el usuario confirma."""

    def __init__(self, parent, servicio, codigos: list[str], modo: str):
        super().__init__(parent)
        self.servicio, self.codigos, self.modo = servicio, codigos, modo
        self.setWindowTitle("Subir o bajar precios por porcentaje" if modo == "pct" else "Poner el mismo precio a un grupo")
        self.resize(720, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"Se aplicará a los <b>{len(codigos)}</b> códigos de la lista filtrada actual."))
        form = QFormLayout()
        self.valor = QDoubleSpinBox()
        self.valor.setDecimals(2)
        if modo == "pct":
            self.valor.setRange(-99.99, 1000)
            self.valor.setSuffix(" %")
            self.valor.setValue(10)
            form.addRow("Porcentaje (negativo = baja):", self.valor)
            v.addWidget(QLabel("Solo cambia los códigos que ya tienen precio."))
        else:
            self.valor.setRange(0, 10_000_000)
            self.valor.setPrefix("$ ")
            form.addRow("Precio para todos:", self.valor)
        v.addLayout(form)
        self.t = tabla(["Código", "Producto", "Actual", "Nuevo", "En existencia"])
        v.addWidget(self.t, 1)
        self.lbl = QLabel()
        v.addWidget(self.lbl)
        self.valor.valueChanged.connect(self._previa)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Aplicar cambios")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._previa()

    def propuesta(self) -> list[dict]:
        if self.modo == "pct":
            return self.servicio.proponer_porcentaje(self.codigos, self.valor.value())
        return self.servicio.proponer_precio_fijo(self.codigos, self.valor.value())

    def _previa(self) -> None:
        existencias = self.servicio.app.inventario.mapa_existencias()
        cambios = [f for f in self.propuesta() if f["cambia"]]
        self.t.setRowCount(len(cambios))
        for i, f in enumerate(cambios):
            self.t.setItem(i, 0, celda(f["codigo"]))
            self.t.setItem(i, 1, celda(f["nombre"]))
            self.t.setItem(i, 2, celda(f"${f['actual']:,.2f}", DERECHA))
            self.t.setItem(i, 3, celda(f"${f['nuevo']:,.2f}", DERECHA))
            self.t.setItem(i, 4, celda_existencia(existencias.get(f["codigo"])))
        self.t.resizeColumnsToContents()
        self.lbl.setText(f"<b>{len(cambios)}</b> precios cambiarán. Se puede deshacer después.")


class PaginaPrecios(QWidget):
    titulo = "Precios"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.s = app.servicio_precios
        self._cargando = False

        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Precios</h2>"))

        f = QHBoxLayout()
        self.c_mat, self.c_sub, self.c_med = QComboBox(), QComboBox(), QComboBox()
        self.ed_buscar = QLineEdit()
        self.ed_buscar.setPlaceholderText("Buscar por código o nombre…")
        self.chk_sin = QCheckBox("Solo sin precio")
        for etiqueta, w in (("Material:", self.c_mat), ("Subtipo:", self.c_sub), ("Medida:", self.c_med)):
            f.addWidget(QLabel(etiqueta))
            f.addWidget(w)
        f.addWidget(self.ed_buscar, 1)
        f.addWidget(self.chk_sin)
        raiz.addLayout(f)

        self.t = tabla(["Código", "Producto", "Medida", "Precio ($)", "En existencia"], editable=True)
        self.t.setColumnWidth(0, 80)
        self.t.setColumnWidth(1, 330)
        self.t.setColumnWidth(2, 90)
        raiz.addWidget(self.t, 1)

        b = QHBoxLayout()
        self.lbl = QLabel()
        b.addWidget(self.lbl, 1)
        for texto, fn in (("Subir/bajar %…", lambda: self.cambio_masivo("pct")),
                          ("Mismo precio al grupo…", lambda: self.cambio_masivo("fijo")),
                          ("Deshacer último cambio", self.deshacer),
                          ("Importar CSV…", self.importar),
                          ("Exportar CSV…", self.exportar)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        raiz.addLayout(b)
        raiz.addWidget(QLabel("<i>Haz doble clic en un precio para editarlo; se guarda al instante. "
                              "Las filas en rojo claro no tienen precio.</i>"))

        self.c_mat.currentIndexChanged.connect(self._cambia_material)
        self.c_sub.currentIndexChanged.connect(self._cambia_subtipo)
        self.c_med.currentIndexChanged.connect(self.cargar)
        self.ed_buscar.textChanged.connect(self.cargar)
        self.chk_sin.toggled.connect(self.cargar)
        self.t.itemChanged.connect(self._editado)
        self.refrescar()

    # ------------------------------------------------------------------- filtros
    def refrescar(self) -> None:
        actual = self.c_mat.currentData()
        self.c_mat.blockSignals(True)
        self.c_mat.clear()
        self.c_mat.addItem("(todos)", None)
        for m in self.app.gestion.listar_materiales():
            self.c_mat.addItem(f"{m['clave']} — {m['nombre']}", m["clave"])
        i = self.c_mat.findData(actual)
        self.c_mat.setCurrentIndex(max(i, 0))
        self.c_mat.blockSignals(False)
        self._cambia_material()

    def _cambia_material(self) -> None:
        mat = self.c_mat.currentData()
        self.c_sub.blockSignals(True)
        self.c_sub.clear()
        self.c_sub.addItem("(todos)", None)
        subs = self.app.catalogo.subtipos_de_material(mat) if mat else sorted(
            {s for m in self.app.catalogo.materiales() for s in self.app.catalogo.subtipos_de_material(m)})
        for s in subs:
            self.c_sub.addItem(f"{s} — {self.app.config.get('dic_subcategoria_mostrar', {}).get(s, '')}", s)
        self.c_sub.blockSignals(False)
        self._cambia_subtipo()

    def _cambia_subtipo(self) -> None:
        mat, sub = self.c_mat.currentData(), self.c_sub.currentData()
        self.c_med.blockSignals(True)
        self.c_med.clear()
        self.c_med.addItem("(todas)", None)
        if mat:
            medidas = [m for m in (self.app.catalogo.medidas_de_codigo(mat, sub) if sub else
                                   self.app.config.get("restricciones_material", {}).get(mat, []))]
            for m in sorted(medidas):
                self.c_med.addItem(f"{m} — {self.app.catalogo.obtener_medida_legible(mat, m)}", m)
        self.c_med.blockSignals(False)
        self.cargar()

    # --------------------------------------------------------------------- tabla
    def _filas(self):
        return self.s.filas(self.c_mat.currentData(), self.c_sub.currentData(), self.c_med.currentData(),
                            self.chk_sin.isChecked(), self.ed_buscar.text())

    def cargar(self) -> None:
        filas = self._filas()
        existencias = self.app.inventario.mapa_existencias()
        self._cargando = True
        self.t.setRowCount(len(filas))
        for i, f in enumerate(filas):
            self.t.setItem(i, 0, celda(f["codigo"]))
            self.t.setItem(i, 1, celda(f["nombre"]))
            self.t.setItem(i, 2, celda(f["medida"]))
            self.t.setItem(i, 3, celda(dinero(f["precio"]), DERECHA, editable=True))
            self.t.setItem(i, 4, celda_existencia(existencias.get(f["codigo"])))
            if f["precio"] <= 0:
                for c in range(5):
                    pintar(self.t.item(i, c), "sin_precio")
        self._cargando = False
        sin = sum(1 for f in filas if f["precio"] <= 0)
        self.lbl.setText(f"{len(filas)} códigos — {sin} sin precio")

    def _editado(self, item) -> None:
        if self._cargando or item.column() != 3:
            return
        codigo = self.t.item(item.row(), 0).text()
        try:
            precio = parse_dinero(item.text())
            self.s.establecer(codigo, precio)
        except ValueError as e:
            avisar(self, str(e), "Precio no válido", QMessageBox.Warning)
            precio = self.app.precios.get(codigo)
        self._cargando = True
        item.setText(dinero(precio))
        self.t.setItem(item.row(), 4, celda_existencia(self.app.inventario.existencia(codigo)))      # rehace su color propio
        for c in range(5):
            if precio <= 0:
                pintar(self.t.item(item.row(), c), "sin_precio")
            elif c < 4:
                limpiar(self.t.item(item.row(), c))
        self._cargando = False

    # --------------------------------------------------------------- operaciones
    @seguro
    def cambio_masivo(self, modo: str) -> None:
        codigos = [f["codigo"] for f in self._filas()]
        if not codigos:
            return avisar(self, "No hay códigos en la lista filtrada.")
        dlg = DialogoCambioMasivo(self, self.s, codigos, modo)
        if dlg.exec() == QDialog.Accepted:
            lote = self.s.aplicar(dlg.propuesta(), "porcentaje" if modo == "pct" else "precio fijo")
            self.cargar()
            avisar(self, "Precios actualizados." if lote else "No había cambios que aplicar.")

    @seguro
    def deshacer(self) -> None:
        if not confirmar(self, "¿Deshacer el último cambio de precios?"):
            return
        n = self.s.deshacer()
        self.cargar()
        avisar(self, f"Se revirtieron {n} precios." if n else "No hay cambios de precios por deshacer.")

    @seguro
    def importar(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar precios (CSV: codigo,precio)", "", "CSV (*.csv)")
        if ruta:
            n, errores = self.s.importar_csv(ruta)
            self.cargar()
            texto = f"{n} precios importados."
            if errores:
                texto += f"\n\n{len(errores)} líneas con error:\n" + "\n".join(errores[:10])
            avisar(self, texto)

    @seguro
    def exportar(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar precios", str(self.app.rutas.salidas / "precios.csv"), "CSV (*.csv)")
        if ruta:
            avisar(self, f"{self.s.exportar_csv(ruta)} precios exportados.")
