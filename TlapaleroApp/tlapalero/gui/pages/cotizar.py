"""Página: armar cotizaciones y exportarlas a PDF/JSON."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QCompleter, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from ..escaneo import codigo_desde_texto
from ..util import (DERECHA, abrir_ruta, avisar, celda, celda_existencia, claves_marcadas, confirmar, lista_con_checks, seguro,
                    tabla)


class DialogoMasivo(QDialog):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle("Agregar un material completo (cotización masiva)")
        self.resize(420, 520)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.c_mat = QComboBox()
        for m in app.gestion.listar_materiales():
            self.c_mat.addItem(f"{m['clave']} — {m['nombre']}", m["clave"])
        self.cant = QSpinBox()
        self.cant.setRange(1, 100000)
        form.addRow("Material:", self.c_mat)
        form.addRow("Cantidad por código:", self.cant)
        v.addLayout(form)
        v.addWidget(QLabel("Medidas a incluir (se omiten los códigos sin precio):"))
        self.lista = lista_con_checks([])
        v.addWidget(self.lista, 1)
        self.c_mat.currentIndexChanged.connect(self._medidas)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._medidas()

    def _medidas(self) -> None:
        mat = self.c_mat.currentData()
        self.lista.clear()
        from PySide6.QtWidgets import QListWidgetItem
        for m in sorted(self.app.config.get("restricciones_material", {}).get(mat, [])):
            it = QListWidgetItem(f"{m} — {self.app.catalogo.obtener_medida_legible(mat, m)}")
            it.setData(Qt.UserRole, m)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.lista.addItem(it)

    def resultado(self):
        return self.c_mat.currentData(), claves_marcadas(self.lista), self.cant.value()


class PaginaCotizar(QWidget):
    titulo = "Cotizar"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cot = app.nueva_cotizacion()
        self._cargando = False
        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Cotización</h2>"))

        f = QHBoxLayout()
        self.ed_codigo = QLineEdit()
        self.ed_codigo.setPlaceholderText("Escribe un código (4 caracteres) o parte del nombre…")
        self.cant = QSpinBox()
        self.cant.setRange(1, 100000)
        b_add = QPushButton("Agregar")
        b_add.setObjectName("primario")
        b_add.clicked.connect(self.agregar)
        self.ed_codigo.returnPressed.connect(self.agregar)
        b_mas = QPushButton("Agregar material completo…")
        b_mas.clicked.connect(self.masivo)
        f.addWidget(self.ed_codigo, 1)
        f.addWidget(QLabel("Cantidad:"))
        f.addWidget(self.cant)
        f.addWidget(b_add)
        f.addWidget(b_mas)
        raiz.addLayout(f)

        self.t = tabla(["Código", "Producto", "Cant.", "Precio", "Subtotal", "En existencia"], editable=True)
        self.t.setColumnWidth(0, 80)
        self.t.setColumnWidth(1, 330)
        self.t.itemChanged.connect(self._cantidad_editada)
        raiz.addWidget(self.t, 1)

        b = QHBoxLayout()
        self.lbl_total = QLabel()
        self.lbl_total.setObjectName("total")
        b.addWidget(self.lbl_total, 1)
        for texto, fn in (("Quitar seleccionado", self.quitar), ("Limpiar todo", self.limpiar),
                          ("Exportar PDF…", self.exportar_pdf), ("Exportar JSON…", self.exportar_json)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        raiz.addLayout(b)
        raiz.addWidget(QLabel("<i>Haz doble clic en la cantidad para cambiarla. Los precios vienen de la pestaña Precios.</i>"))
        self._completer_modelo()
        self._pintar()

    # --------------------------------------------------------------- búsqueda
    def _completer_modelo(self) -> None:
        cat = self.app.catalogo
        self._opciones = [f"{c}  —  {cat.generar_clave_mostrar(c)}" for c in cat.todos_los_codigos()]
        comp = QCompleter(self._opciones, self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        comp.setMaxVisibleItems(12)
        self.ed_codigo.setCompleter(comp)

    def refrescar(self) -> None:
        self._completer_modelo()
        for it in self.cot.items:   # los precios pueden haber cambiado
            it["precio_unitario"] = self.app.catalogo.obtener_precio(it["codigo"])
            it["subtotal"] = it["cantidad"] * it["precio_unitario"]
        self._pintar()

    # ----------------------------------------------------------------- acciones
    @seguro
    def agregar(self) -> None:
        texto = self.ed_codigo.text().strip()
        if not texto:
            return
        codigo = codigo_desde_texto(self, self.app, texto)
        if codigo is None:
            self.ed_codigo.selectAll()
            return
        item = self.cot.agregar(codigo, self.cant.value())
        self.ed_codigo.clear()
        self.cant.setValue(1)
        self._pintar()
        self.t.scrollToBottom()
        if item["precio_unitario"] <= 0:
            avisar(self, f"El código {codigo} no tiene precio todavía; se agregó con $0.00.")

    @seguro
    def masivo(self) -> None:
        dlg = DialogoMasivo(self, self.app)
        if dlg.exec() == QDialog.Accepted:
            mat, medidas, cant = dlg.resultado()
            if not medidas:
                return avisar(self, "Marca al menos una medida.")
            n = self.cot.agregar_masivo(mat, medidas, cant)
            self._pintar()
            avisar(self, f"{n} códigos agregados (los que no tienen precio se omitieron).")

    def quitar(self) -> None:
        filas = self.t.selectionModel().selectedRows()
        if filas:
            self.cot.quitar(filas[0].row())
            self._pintar()

    def limpiar(self) -> None:
        if self.cot.items and confirmar(self, "¿Vaciar la cotización?"):
            self.cot.items.clear()
            self._pintar()

    def _cantidad_editada(self, item) -> None:
        if self._cargando or item.column() != 2:
            return
        fila = item.row()
        try:
            cant = int(item.text())
            if cant <= 0:
                raise ValueError
        except ValueError:
            avisar(self, "La cantidad debe ser un número entero mayor a 0.")
            return self._pintar()
        it = self.cot.items[fila]
        it["cantidad"], it["subtotal"] = cant, cant * it["precio_unitario"]
        self._pintar()

    def _pintar(self) -> None:
        self._cargando = True
        self.t.setRowCount(len(self.cot.items))
        existencias = self.app.inventario.mapa_existencias()
        for i, it in enumerate(self.cot.items):
            self.t.setItem(i, 0, celda(it["codigo"]))
            self.t.setItem(i, 1, celda(it["clave_mostrar"]))
            self.t.setItem(i, 2, celda(it["cantidad"], DERECHA, editable=True))
            self.t.setItem(i, 3, celda(f"${it['precio_unitario']:,.2f}", DERECHA))
            self.t.setItem(i, 4, celda(f"${it['subtotal']:,.2f}", DERECHA))
            self.t.setItem(i, 5, celda_existencia(existencias.get(it["codigo"])))
        self._cargando = False
        self.lbl_total.setText(f"{len(self.cot.items)} ítems — TOTAL: ${self.cot.total:,.2f}")

    @seguro
    def exportar_pdf(self) -> None:
        if not self.cot.items:
            return avisar(self, "La cotización está vacía.")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar cotización", str(self.app.rutas.salidas / "cotizacion.pdf"), "PDF (*.pdf)")
        if ruta:
            self.cot.a_pdf(ruta, logo=self.app.logo())
            if confirmar(self, "PDF guardado. ¿Abrirlo ahora?"):
                abrir_ruta(ruta)

    @seguro
    def exportar_json(self) -> None:
        if not self.cot.items:
            return avisar(self, "La cotización está vacía.")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar cotización", str(self.app.rutas.salidas / "cotizacion.json"), "JSON (*.json)")
        if ruta:
            self.cot.a_json(ruta)
            avisar(self, "Cotización guardada.")
