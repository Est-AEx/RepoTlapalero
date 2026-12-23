"""Página: vender (descuenta existencias), historial, facturas en PDF y resumen."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
                               QDoubleSpinBox)

from ...core.ventas import FORMAS_PAGO, ErrorVenta
from ..util import DERECHA, abrir_ruta, avisar, celda, confirmar, fila_seleccionada, seguro, tabla
from .alertas import mostrar_alertas


class DialogoNegocio(QDialog):
    """Datos que salen impresos en la factura."""

    def __init__(self, parent, datos: dict):
        super().__init__(parent)
        self.setWindowTitle("Datos del negocio para la factura")
        self.resize(460, 260)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.nombre = QLineEdit(datos["nombre"])
        self.direccion = QLineEdit(datos["direccion"])
        self.telefono = QLineEdit(datos["telefono"])
        self.rfc = QLineEdit(datos["rfc"])
        self.iva = QDoubleSpinBox()
        self.iva.setRange(0, 99)
        self.iva.setDecimals(2)
        self.iva.setSuffix(" %")
        self.iva.setValue(datos["iva_tasa"] * 100)
        for et, w in (("Nombre:", self.nombre), ("Dirección:", self.direccion), ("Teléfono:", self.telefono),
                      ("RFC:", self.rfc), ("IVA incluido en los precios:", self.iva)):
            form.addRow(et, w)
        v.addLayout(form)
        v.addWidget(QLabel("<i>0 % = la factura no desglosa IVA. Es un comprobante interno, no un CFDI.</i>"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def valores(self) -> dict:
        return dict(nombre=self.nombre.text(), direccion=self.direccion.text(), telefono=self.telefono.text(),
                    rfc=self.rfc.text(), iva_tasa=self.iva.value() / 100)


class PaginaVentas(QWidget):
    titulo = "Ventas"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.ven = app.ventas
        self.inv = app.inventario
        self.cot = self.ven.nueva()
        self._cargando = False
        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Ventas</h2>"))
        tabs = QTabWidget()
        raiz.addWidget(tabs, 1)
        tabs.addTab(self._tab_nueva(), "Nueva venta")
        tabs.addTab(self._tab_historial(), "Historial y facturas")
        tabs.currentChanged.connect(lambda i: self._pintar_historial() if i == 1 else None)
        self._completer()
        self._pintar()

    # ------------------------------------------------------------ nueva venta
    def _tab_nueva(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        f = QHBoxLayout()
        self.ed_codigo = QLineEdit()
        self.ed_codigo.setPlaceholderText("Escribe un código (4 caracteres) o parte del nombre…")
        self.cant = QSpinBox()
        self.cant.setRange(1, 100000)
        b_add = QPushButton("Agregar")
        b_add.setObjectName("primario")
        b_add.clicked.connect(self.agregar)
        self.ed_codigo.returnPressed.connect(self.agregar)
        f.addWidget(self.ed_codigo, 1)
        f.addWidget(QLabel("Cantidad:"))
        f.addWidget(self.cant)
        f.addWidget(b_add)
        v.addLayout(f)

        self.t = tabla(["Código", "Producto", "Cant.", "Precio", "Subtotal", "En existencia"], editable=True)
        h = self.t.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for col, ancho in ((0, 80), (2, 70), (3, 100), (4, 110), (5, 110)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            self.t.setColumnWidth(col, ancho)
        self.t.itemChanged.connect(self._cantidad_editada)
        v.addWidget(self.t, 1)

        d = QHBoxLayout()
        self.ed_cliente = QLineEdit()
        self.ed_cliente.setPlaceholderText("Cliente (opcional)")
        self.c_pago = QComboBox()
        for p in FORMAS_PAGO:
            self.c_pago.addItem(p.capitalize(), p)
        self.ed_nota = QLineEdit()
        self.ed_nota.setPlaceholderText("Nota (opcional)")
        d.addWidget(self.ed_cliente, 2)
        d.addWidget(QLabel("Pago:"))
        d.addWidget(self.c_pago)
        d.addWidget(self.ed_nota, 2)
        v.addLayout(d)

        b = QHBoxLayout()
        self.lbl_total = QLabel()
        self.lbl_total.setObjectName("total")
        b.addWidget(self.lbl_total, 1)
        for texto, fn in (("Quitar seleccionado", self.quitar), ("Vaciar", self.limpiar)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        self.b_confirmar = QPushButton("Confirmar venta")
        self.b_confirmar.setObjectName("primario")
        self.b_confirmar.clicked.connect(self.confirmar)
        b.addWidget(self.b_confirmar)
        v.addLayout(b)
        v.addWidget(QLabel("<i>Al confirmar se descuentan las existencias de los productos controlados y se avisa si alguno "
                           "queda agotado o por agotarse. Doble clic en la cantidad para cambiarla.</i>"))
        return w

    def _completer(self) -> None:
        cat = self.app.catalogo
        comp = QCompleter([f"{c}  —  {cat.generar_clave_mostrar(c)}" for c in cat.todos_los_codigos()], self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        comp.setMaxVisibleItems(12)
        self.ed_codigo.setCompleter(comp)

    def refrescar(self) -> None:
        self._completer()
        for it in self.cot.items:           # los precios pueden haber cambiado
            it["precio_unitario"] = self.app.catalogo.obtener_precio(it["codigo"])
            it["subtotal"] = it["cantidad"] * it["precio_unitario"]
        self._pintar()

    @seguro
    def agregar(self) -> None:
        texto = self.ed_codigo.text().strip()
        if not texto:
            return
        codigo = texto.split()[0].upper()
        item = self.cot.agregar(codigo, self.cant.value())
        self.ed_codigo.clear()
        self.cant.setValue(1)
        self._pintar()
        self.t.scrollToBottom()
        if item["precio_unitario"] <= 0:
            avisar(self, f"{codigo} no tiene precio: no se podrá vender hasta capturarlo en la pestaña Precios.")

    def quitar(self) -> None:
        fila = fila_seleccionada(self.t)
        if fila is not None:
            self.cot.quitar(fila)
            self._pintar()

    def limpiar(self) -> None:
        if self.cot.items and confirmar(self, "¿Vaciar la venta en curso?"):
            self.cot.items.clear()
            self._pintar()

    def _cantidad_editada(self, item) -> None:
        if self._cargando or item.column() != 2:
            return
        try:
            n = int(item.text())
            if n <= 0:
                raise ValueError
        except ValueError:
            avisar(self, "La cantidad debe ser un número entero mayor a 0.")
            return self._pintar()
        it = self.cot.items[item.row()]
        it["cantidad"], it["subtotal"] = n, n * it["precio_unitario"]
        self._pintar()

    def _pintar(self) -> None:
        self._cargando = True
        self.t.setRowCount(len(self.cot.items))
        pedido: dict[str, int] = {}
        for it in self.cot.items:
            pedido[it["codigo"]] = pedido.get(it["codigo"], 0) + it["cantidad"]
        for i, it in enumerate(self.cot.items):
            hay = self.inv.existencia(it["codigo"])
            falta = hay is not None and hay < pedido[it["codigo"]]
            celdas = [celda(it["codigo"]), celda(it["clave_mostrar"]), celda(it["cantidad"], DERECHA, editable=True),
                      celda(f"${it['precio_unitario']:,.2f}", DERECHA), celda(f"${it['subtotal']:,.2f}", DERECHA),
                      celda("sin control" if hay is None else hay, DERECHA)]
            for j, c in enumerate(celdas):
                if falta or it["precio_unitario"] <= 0:
                    c.setBackground(QColor("#f8d7da"))
                self.t.setItem(i, j, c)
        self._cargando = False
        self.lbl_total.setText(f"{len(self.cot.items)} renglón(es) — TOTAL: ${self.cot.total:,.2f}")
        self.b_confirmar.setEnabled(bool(self.cot.items))

    @seguro
    def confirmar(self) -> None:
        if not self.cot.items:
            return
        args = dict(cliente=self.ed_cliente.text(), pago=self.c_pago.currentData(), nota=self.ed_nota.text())
        try:
            venta = self.ven.confirmar(self.cot, **args)
        except ErrorVenta as e:
            if "No alcanza la existencia" not in str(e):
                raise
            if not confirmar(self, f"{e}\n\n¿Vender de todos modos? El inventario quedará en negativo.",
                             "Existencia insuficiente"):
                return
            venta = self.ven.confirmar(self.cot, permitir_sin_existencia=True, **args)
        self.cot = self.ven.nueva()
        self.ed_cliente.clear()
        self.ed_nota.clear()
        self.c_pago.setCurrentIndex(0)
        self._pintar()
        mostrar_alertas(self, venta.alertas)
        if confirmar(self, f"Venta {venta.folio_texto} guardada por ${venta.total:,.2f}.\n¿Generar la factura en PDF?",
                     "Venta guardada"):
            self._abrir_factura(venta.folio)

    # -------------------------------------------------------------- historial
    def _tab_historial(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        f = QHBoxLayout()
        self.chk_hoy = QCheckBox("Solo hoy")
        self.chk_hoy.setChecked(True)
        self.chk_hoy.toggled.connect(lambda *_: self._pintar_historial())
        self.lbl_resumen = QLabel()
        f.addWidget(self.chk_hoy)
        f.addWidget(self.lbl_resumen, 1)
        b_neg = QPushButton("Datos del negocio…")
        b_neg.clicked.connect(self.datos_negocio)
        f.addWidget(b_neg)
        v.addLayout(f)
        self.th = tabla(["Folio", "Fecha", "Cliente", "Pago", "Total", "Estado"])
        self.th.setColumnWidth(1, 150)
        self.th.setColumnWidth(2, 200)
        self.th.itemDoubleClicked.connect(lambda _i: self.factura())
        v.addWidget(self.th, 1)
        self.lbl_detalle = QLabel()
        self.lbl_detalle.setWordWrap(True)
        self.th.itemSelectionChanged.connect(self._detalle)
        v.addWidget(self.lbl_detalle)
        b = QHBoxLayout()
        for texto, fn in (("Factura PDF…", self.factura), ("Cancelar venta…", self.cancelar)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        return w

    def _pintar_historial(self) -> None:
        desde = date.today() if self.chk_hoy.isChecked() else None
        ventas = self.ven.listar(desde=desde, limite=500)
        self.th.setRowCount(len(ventas))
        for i, v in enumerate(ventas):
            celdas = [celda(v.folio_texto, dato=v.folio), celda(v.fecha), celda(v.cliente), celda(v.pago),
                      celda(f"${v.total:,.2f}", DERECHA), celda("" if v.activa else "CANCELADA")]
            for j, c in enumerate(celdas):
                if not v.activa:
                    c.setForeground(QColor("#999999"))
                self.th.setItem(i, j, c)
        r = self.ven.resumen(desde=desde)
        self.lbl_resumen.setText(f"<b>{r['ventas']}</b> venta(s) — total <b>${r['total']:,.2f}</b> — "
                                 f"ticket promedio ${r['ticket_promedio']:,.2f}"
                                 + (f" — {r['canceladas']} cancelada(s)" if r["canceladas"] else ""))
        self._detalle()

    def _folio(self) -> int | None:
        fila = fila_seleccionada(self.th)
        return self.th.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    def _detalle(self) -> None:
        folio = self._folio()
        if folio is None:
            return self.lbl_detalle.setText("")
        v = self.ven.obtener(folio)
        self.lbl_detalle.setText("<br>".join(f"{i['cantidad']} × {i['descripcion']} — ${i['subtotal']:,.2f}" for i in v.items[:12])
                                 + (f"<br>… y {len(v.items) - 12} más" if len(v.items) > 12 else ""))

    def _abrir_factura(self, folio: int) -> None:
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar factura",
                                              str(self.app.rutas.salidas / f"factura_{folio:06d}.pdf"), "PDF (*.pdf)")
        if ruta:
            self.ven.factura_pdf(folio, ruta)
            if confirmar(self, "Factura guardada. ¿Abrirla ahora?"):
                abrir_ruta(ruta)

    @seguro
    def factura(self) -> None:
        folio = self._folio()
        if folio is None:
            return avisar(self, "Selecciona una venta de la lista.")
        self._abrir_factura(folio)

    @seguro
    def cancelar(self) -> None:
        folio = self._folio()
        if folio is None:
            return avisar(self, "Selecciona una venta de la lista.")
        v = self.ven.obtener(folio)
        if confirmar(self, f"¿Cancelar la venta {v.folio_texto} por ${v.total:,.2f}?\n"
                           "Las piezas regresarán al inventario (de los productos controlados).", "Cancelar venta"):
            self.ven.cancelar(folio)
            self._pintar_historial()

    @seguro
    def datos_negocio(self) -> None:
        d = DialogoNegocio(self, self.ven.datos_negocio())
        if d.exec() == QDialog.Accepted:
            self.ven.guardar_datos_negocio(**d.valores())
