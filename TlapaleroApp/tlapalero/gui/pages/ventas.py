"""Página: vender (descuenta existencias), Público general, Facturas, tickets y exportación para facturar."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QDialog, QDialogButtonBox, QDateEdit, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QPushButton,
                               QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from ...core.ventas import ESTADOS_PAGO, ETIQUETAS_PAGO, FORMAS_PAGO, ErrorCreditoRevision, ErrorVenta
from ..escaneo import codigo_desde_texto
from ..util import DERECHA, abrir_ruta, avisar, celda, celda_existencia, confirmar, fila_seleccionada, pintar, seguro, tabla
from .alertas import mostrar_alertas
from .carteras import DialogoRegistro



class DialogoNegocio(QDialog):
    """Datos que salen impresos en la nota de venta y el ticket."""

    def __init__(self, parent, datos: dict):
        super().__init__(parent)
        self.setWindowTitle("Datos del negocio")
        self.resize(480, 320)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.nombre = QLineEdit(datos["nombre"])
        self.direccion = QLineEdit(datos["direccion"])
        self.telefono = QLineEdit(datos["telefono"])
        self.rfc = QLineEdit(datos["rfc"])
        self.cp = QLineEdit(datos["cp"])
        self.cp.setPlaceholderText("5 dígitos (lo pide la factura global)")
        self.iva = QDoubleSpinBox()
        self.iva.setRange(0, 99)
        self.iva.setDecimals(2)
        self.iva.setSuffix(" %")
        self.iva.setValue(datos["iva_tasa"] * 100)
        self.descuento = QDoubleSpinBox()
        self.descuento.setRange(0, 99)
        self.descuento.setDecimals(2)
        self.descuento.setSuffix(" %")
        self.descuento.setValue(datos["descuento_efectivo"] * 100)
        self.ancho = QComboBox()
        self.ancho.addItem("58 mm (~32 caracteres)", 58)
        self.ancho.addItem("80 mm (~48 caracteres)", 80)
        self.ancho.setCurrentIndex(0 if datos["ticket_ancho"] == 58 else 1)
        for et, w in (("Nombre:", self.nombre), ("Dirección:", self.direccion), ("Teléfono:", self.telefono),
                      ("RFC:", self.rfc), ("Código postal:", self.cp), ("IVA incluido en los precios:", self.iva),
                      ("Descuento por pago en efectivo:", self.descuento),
                      ("Ticket por defecto:", self.ancho)):
            form.addRow(et, w)
        v.addLayout(form)
        v.addWidget(QLabel("<i>IVA 0 % = no se desglosa. La nota de venta y el ticket no son comprobantes fiscales (CFDI).</i>"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def valores(self) -> dict:
        return dict(nombre=self.nombre.text(), direccion=self.direccion.text(), telefono=self.telefono.text(),
                    rfc=self.rfc.text(), cp=self.cp.text(), iva_tasa=self.iva.value() / 100,
                    descuento_efectivo=self.descuento.value() / 100,
                    ticket_ancho=self.ancho.currentData())


class PaginaVentas(QWidget):
    titulo = "Ventas"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.ven = app.ventas
        self.inv = app.inventario
        self.cot = self.ven.nueva()
        self._cargando = False
        self.hist: dict[str, dict] = {}
        raiz = QVBoxLayout(self)
        cab = QHBoxLayout()
        cab.addWidget(QLabel("<h2>Ventas</h2>"))
        cab.addStretch(1)
        b_neg = QPushButton("Datos del negocio…")
        b_neg.clicked.connect(self.datos_negocio)
        self.b_neg = b_neg
        cab.addWidget(b_neg)
        raiz.addLayout(cab)
        self.tabs = QTabWidget()
        raiz.addWidget(self.tabs, 1)
        self.tabs.addTab(self._tab_nueva(), "Nueva venta")
        self.tabs.addTab(self._tab_historial("publico"), "Público general")
        self.tabs.addTab(self._tab_historial("factura"), "Facturas")
        self.tabs.currentChanged.connect(lambda _i: self.refrescar())
        self._completer()
        self.refrescar()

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
        self.chk_factura = QCheckBox("El cliente pide factura")
        self.chk_factura.toggled.connect(self._factura_cambio)
        self.c_cliente = QComboBox()
        self.c_cliente.setMinimumWidth(260)
        self.c_cliente.setVisible(False)
        self.b_cliente = QPushButton("Cliente nuevo…")
        self.b_cliente.setVisible(False)
        self.b_cliente.clicked.connect(self.cliente_nuevo)
        self.ed_cliente = QLineEdit()
        self.ed_cliente.setPlaceholderText("Nombre del cliente (opcional)")
        d.addWidget(self.chk_factura)
        d.addWidget(self.c_cliente, 1)
        d.addWidget(self.b_cliente)
        d.addWidget(self.ed_cliente, 1)
        v.addLayout(d)
        d2 = QHBoxLayout()
        self.c_pago = QComboBox()
        for p in FORMAS_PAGO:
            self.c_pago.addItem(ETIQUETAS_PAGO[p], p)
        self.ed_nota = QLineEdit()
        self.ed_nota.setPlaceholderText("Nota (opcional)")
        self.c_pago.currentIndexChanged.connect(lambda *_: self._pintar())     # el descuento depende de la forma de pago
        d2.addWidget(QLabel("Pago:"))
        d2.addWidget(self.c_pago)
        d2.addWidget(self.ed_nota, 1)
        v.addLayout(d2)

        # --- envío a domicilio, pago diferido y subrogado
        d3 = QHBoxLayout()
        self.chk_domicilio = QCheckBox("Envío a domicilio")
        self.chk_domicilio.toggled.connect(self._campos_cambio)
        self.c_direccion = QComboBox()
        self.c_direccion.setMinimumWidth(240)
        self.b_direccion = QPushButton("Dirección nueva…")
        self.b_direccion.clicked.connect(self.direccion_nueva)
        self.c_subrogado = QComboBox()
        self.c_subrogado.setToolTip("Subrogado: a quién se le vende en nombre del cliente (sale impreso en el ticket y la nota)")
        self.b_subrogado = QPushButton("Subrogado nuevo…")
        self.b_subrogado.clicked.connect(self.subrogado_nuevo)
        for w_ in (self.chk_domicilio, self.c_direccion, self.b_direccion, self.c_subrogado, self.b_subrogado):
            d3.addWidget(w_)
        d3.addStretch(1)
        v.addLayout(d3)
        d4 = QHBoxLayout()
        self.c_estado = QComboBox()
        for k, et in ESTADOS_PAGO.items():
            self.c_estado.addItem(et, k)
        self.c_estado.currentIndexChanged.connect(self._campos_cambio)
        self.sp_anticipo = QDoubleSpinBox()
        self.sp_anticipo.setRange(0, 10_000_000)
        self.sp_anticipo.setDecimals(2)
        self.sp_anticipo.setPrefix("Anticipo $")
        self.ed_promesa = QDateEdit(QDate.currentDate().addDays(7))
        self.ed_promesa.setCalendarPopup(True)
        self.ed_promesa.setDisplayFormat("yyyy-MM-dd")
        self.lbl_promesa = QLabel("Pagará el resto hacia el:")
        self.c_cliente.currentIndexChanged.connect(self._cliente_elegido)
        for w_ in (QLabel("Estado del pago:"), self.c_estado, self.sp_anticipo, self.lbl_promesa, self.ed_promesa):
            d4.addWidget(w_)
        d4.addStretch(1)
        v.addLayout(d4)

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
        v.addWidget(QLabel("<i>Sin factura la venta cae en «Público general»; con factura, en «Facturas» (con los datos fiscales del cliente "
                           "tal como estén hoy). Al confirmar se descuentan las existencias de los productos controlados.</i>"))
        return w

    def _completer(self) -> None:
        cat = self.app.catalogo
        comp = QCompleter([f"{c}  —  {cat.generar_clave_mostrar(c)}" for c in cat.todos_los_codigos()], self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        comp.setMaxVisibleItems(12)
        self.ed_codigo.setCompleter(comp)

    def _llenar_clientes(self, elegir: int | None = None) -> None:
        actual = elegir if elegir is not None else self.c_cliente.currentData()
        self.c_cliente.clear()
        self.c_cliente.addItem("— elige un cliente —", None)
        for c in self.app.clientes.listar():
            self.c_cliente.addItem(f"{c['nombre']}  {c['rfc']}", c["id"])
        i = self.c_cliente.findData(actual)
        self.c_cliente.setCurrentIndex(max(i, 0))

    def _factura_cambio(self, activo: bool) -> None:
        self._campos_cambio()

    def _necesita_cliente(self) -> bool:
        return (self.chk_factura.isChecked() or self.chk_domicilio.isChecked()
                or (self.c_estado.currentData() or "pagado") in ("a_cuenta", "pago_posterior"))

    def _campos_cambio(self, *_):
        """Muestra solo lo que aplica: cliente de la cartera (factura, domicilio o pago diferido), dirección, anticipo y fecha."""
        necesita = self._necesita_cliente()
        estado = self.c_estado.currentData() or "pagado"
        self.c_cliente.setVisible(necesita)
        self.b_cliente.setVisible(necesita)
        self.ed_cliente.setVisible(not necesita)
        if necesita and self.c_cliente.count() == 0:
            self._llenar_clientes()
        self.c_direccion.setVisible(self.chk_domicilio.isChecked())
        self.b_direccion.setVisible(self.chk_domicilio.isChecked())
        self.c_subrogado.setVisible(necesita)
        self.b_subrogado.setVisible(necesita)
        self.sp_anticipo.setVisible(estado != "pagado")
        self.ed_promesa.setVisible(estado in ("a_cuenta", "pago_posterior", "contra_entrega"))
        self.lbl_promesa.setVisible(self.ed_promesa.isVisible())

    def _cliente_elegido(self, *_):
        self._llenar_dependientes()

    def _llenar_dependientes(self) -> None:
        """Direcciones y subrogados del cliente elegido."""
        cid = self.c_cliente.currentData()
        self.c_direccion.clear()
        self.c_subrogado.clear()
        self.c_subrogado.addItem("Sin subrogado", None)
        if cid is None:
            self.c_direccion.addItem("— elige primero un cliente —", None)
            return
        dirs = self.app.clientes.direcciones(cid)
        if not dirs:
            self.c_direccion.addItem("— el cliente no tiene direcciones —", None)
        for d in dirs:
            self.c_direccion.addItem((d["etiqueta"] + ": " if d["etiqueta"] else "") + d["direccion"], d["id"])
        for sub in self.app.clientes.subrogados(cid):
            self.c_subrogado.addItem(sub["nombre"], sub["id"])

    @seguro
    def direccion_nueva(self) -> None:
        cid = self.c_cliente.currentData()
        if cid is None:
            return avisar(self, "Primero elige o crea al cliente.")
        from .carteras import DialogoDireccion
        d = DialogoDireccion(self)
        if d.exec() == QDialog.Accepted:
            self.app.clientes.agregar_direccion(cid, **d.datos())
            self._llenar_dependientes()
            self.c_direccion.setCurrentIndex(self.c_direccion.count() - 1)

    @seguro
    def subrogado_nuevo(self) -> None:
        cid = self.c_cliente.currentData()
        if cid is None:
            return avisar(self, "Primero elige o crea al cliente.")
        nombre, ok = QInputDialog.getText(self, "Subrogado nuevo", "Nombre de la persona a quien se le vende en nombre del cliente:")
        if ok and nombre.strip():
            self.app.clientes.agregar_subrogado(cid, nombre)
            self._llenar_dependientes()
            self.c_subrogado.setCurrentIndex(self.c_subrogado.count() - 1)

    @seguro
    def cliente_nuevo(self) -> None:
        d = DialogoRegistro(self, self.app.clientes)
        if d.exec() == QDialog.Accepted:
            id_ = self.app.clientes.crear(**d.datos())
            self._llenar_clientes(id_)

    def actualizar_permisos(self) -> None:
        puede = self.app.puede_configurar_negocio
        self.b_neg.setEnabled(puede)
        self.b_neg.setToolTip("" if puede else "Solo el root cambia los datos del negocio y el descuento")

    def refrescar(self) -> None:
        self.actualizar_permisos()
        self._completer()
        self._llenar_clientes()
        for it in self.cot.items:           # los precios pueden haber cambiado
            it["precio_unitario"] = self.app.catalogo.obtener_precio(it["codigo"])
            it["subtotal"] = it["cantidad"] * it["precio_unitario"]
        self._pintar()
        for tipo in self.hist:
            self._pintar_historial(tipo)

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
                      celda_existencia(hay)]
            for j, c in enumerate(celdas):
                if falta or it["precio_unitario"] <= 0:
                    pintar(c, "error")
                self.t.setItem(i, j, c)
        self._cargando = False
        calc = self.ven.calcular(self.cot, self.c_pago.currentData() or "efectivo")
        self.lbl_total.setText(f"{len(self.cot.items)} renglón(es) — " + (
            f"Importe ${calc['bruto']:,.2f} · Descuento efectivo {calc['tasa'] * 100:g}%: -${calc['descuento']:,.2f} — "
            if calc["descuento"] > 0 else "") + f"TOTAL: ${calc['total']:,.2f}")
        self.b_confirmar.setEnabled(bool(self.cot.items))

    @seguro
    def confirmar(self) -> None:
        if not self.cot.items:
            return
        factura, domicilio = self.chk_factura.isChecked(), self.chk_domicilio.isChecked()
        estado = self.c_estado.currentData() or "pagado"
        con_cliente = self._necesita_cliente()
        args = dict(cliente="" if con_cliente else self.ed_cliente.text(), pago=self.c_pago.currentData(),
                    nota=self.ed_nota.text(), factura=factura, cliente_id=self.c_cliente.currentData() if con_cliente else None)
        if con_cliente and args["cliente_id"] is None:
            raise ErrorVenta("Para una venta con factura, a domicilio o con pago diferido elige un cliente de la cartera "
                             "(o créalo en ese momento con «Cliente nuevo…»).")
        if domicilio:
            args.update(entrega="domicilio", direccion_id=self.c_direccion.currentData())
        if self.c_subrogado.currentData() is not None and con_cliente:
            args["subrogado_id"] = self.c_subrogado.currentData()
        if estado != "pagado":
            args.update(estado_pago=estado, anticipo=self.sp_anticipo.value(), metodo_anticipo=self.c_pago.currentData())
            if self.ed_promesa.isVisible():
                args["fecha_promesa"] = self.ed_promesa.date().toString("yyyy-MM-dd")
        extra: dict = {}
        while True:
            try:
                venta = self.ven.confirmar(self.cot, **args, **extra)
                break
            except ErrorCreditoRevision as e:
                if not confirmar(self, f"{e}\n\n¿Continuar de todos modos?", "Crédito a revisión"):
                    return
                extra["confirmar_credito"] = True
            except ErrorVenta as e:
                if "No alcanza la existencia" not in str(e) or extra.get("permitir_sin_existencia"):
                    raise
                if not confirmar(self, f"{e}\n\n¿Vender de todos modos? El inventario quedará en negativo.",
                                 "Existencia insuficiente"):
                    return
                extra["permitir_sin_existencia"] = True
        self.cot = self.ven.nueva()
        self.ed_cliente.clear()
        self.ed_nota.clear()
        self.c_pago.setCurrentIndex(0)
        self.c_estado.setCurrentIndex(0)
        self.sp_anticipo.setValue(0)
        self.chk_domicilio.setChecked(False)
        self.chk_factura.setChecked(False)
        self.c_cliente.setCurrentIndex(0)
        self._campos_cambio()
        self._pintar()
        mostrar_alertas(self, venta.alertas)
        aviso = "\n".join(venta.advertencias)
        if venta.saldo:
            aviso += f"\nSALDO PENDIENTE: ${venta.saldo:,.2f}" + (f" (promesa de pago: {venta.fecha_promesa})" if venta.fecha_promesa else "")
        if confirmar(self, f"Venta {venta.folio_texto} guardada en «{'Facturas' if venta.tipo == 'factura' else 'Público general'}» "
                           f"por ${venta.total:,.2f}.{chr(10) + aviso.strip() if aviso.strip() else ''}\n\n¿Generar el ticket?", "Venta guardada"):
            self._guardar_ticket(venta.folio, self.ven.datos_negocio()["ticket_ancho"])

    # -------------------------------------------------------------- historial
    def _tab_historial(self, tipo: str) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        f = QHBoxLayout()
        chk = QCheckBox("Solo hoy")
        chk.setChecked(True)
        chk.toggled.connect(lambda *_: self._pintar_historial(tipo))
        lbl = QLabel()
        f.addWidget(chk)
        f.addWidget(lbl, 1)
        v.addLayout(f)
        pend = QLabel()
        pend.setWordWrap(True)
        v.addWidget(pend)
        th = tabla(["Folio", "Fecha", "Cliente", "Pago", "Total", "Estado"])
        h = th.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        for col, ancho in ((0, 80), (1, 150), (3, 110), (4, 110), (5, 150)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            th.setColumnWidth(col, ancho)
        th.itemSelectionChanged.connect(lambda: self._detalle(tipo))
        v.addWidget(th, 1)
        det = QLabel()
        det.setWordWrap(True)
        v.addWidget(det)
        b = QHBoxLayout()
        acciones = [("Ticket…", lambda: self.ticket(tipo)), ("Nota de venta PDF (carta)…", lambda: self.nota(tipo)),
                    ("Cancelar venta…", lambda: self.cancelar(tipo))]
        acciones += ([("Exportar corte de público general…", self.exportar_publico), ("Ver cortes…", self.ver_cortes)]
                     if tipo == "publico" else [("Exportar facturas…", self.exportar_facturas)])
        for texto, fn in acciones:
            btn = QPushButton(texto)
            if texto.startswith("Exportar"):
                btn.setObjectName("primario")
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        self.hist[tipo] = dict(chk=chk, lbl=lbl, pend=pend, th=th, det=det)
        if tipo == "publico":                          # alias que usan las pruebas y el resto de la página
            self.chk_hoy, self.th = chk, th
        return w

    def _pintar_historial(self, tipo: str = "publico") -> None:
        h = self.hist[tipo]
        desde = date.today() if h["chk"].isChecked() else None
        ventas = self.ven.listar(desde=desde, limite=500, tipo=tipo)
        h["th"].setRowCount(len(ventas))
        for i, v in enumerate(ventas):
            estado = "CANCELADA" if not v.activa else ("exportada" if v.exportada else "pendiente")
            celdas = [celda(v.folio_texto, dato=v.folio), celda(v.fecha), celda(v.cliente), celda(v.pago),
                      celda(f"${v.total:,.2f}", DERECHA), celda(estado)]
            for j, c in enumerate(celdas):
                if not v.activa:
                    pintar(c, "tenue")
                h["th"].setItem(i, j, c)
        r = self.ven.resumen(desde=desde, tipo=tipo)
        h["lbl"].setText(f"<b>{r['ventas']}</b> venta(s) — total <b>${r['total']:,.2f}</b> — ticket promedio "
                         f"${r['ticket_promedio']:,.2f}" + (f" — {r['canceladas']} cancelada(s)" if r["canceladas"] else ""))
        p = self.app.facturacion.resumen_pendiente()[tipo]
        h["pend"].setText(f"<b>Por facturar:</b> {p['ventas']} venta(s) por ${p['total']:,.2f} "
                          + ("(aún sin incluir en un corte)" if tipo == "publico" else "(aún sin exportar)"))
        self._detalle(tipo)

    def _folio(self, tipo: str):
        th = self.hist[tipo]["th"]
        fila = fila_seleccionada(th)
        return th.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    def _detalle(self, tipo: str) -> None:
        folio = self._folio(tipo)
        det = self.hist[tipo]["det"]
        if folio is None:
            return det.setText("")
        v = self.ven.obtener(folio)
        det.setText("<br>".join(f"{i['cantidad']} × {i['descripcion']} — ${i['subtotal']:,.2f}" for i in v.items[:10])
                    + (f"<br>… y {len(v.items) - 10} más" if len(v.items) > 10 else ""))

    def _pedir_folio(self, tipo: str):
        folio = self._folio(tipo)
        if folio is None:
            avisar(self, "Selecciona una venta de la lista.")
        return folio

    def _guardar_ticket(self, folio: int, ancho: int, formato: str = "pdf") -> None:
        ext = "txt" if formato == "txt" else "pdf"
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar ticket", str(self.app.rutas.salidas / f"ticket_{folio:06d}_{ancho}mm.{ext}"),
                                              f"{ext.upper()} (*.{ext})")
        if ruta:
            self.ven.ticket(folio, ancho, formato, ruta)
            if confirmar(self, "Ticket guardado. ¿Abrirlo ahora?"):
                abrir_ruta(ruta)

    @seguro
    def ticket(self, tipo: str) -> None:
        folio = self._pedir_folio(tipo)
        if folio is None:
            return
        opciones = ["80 mm (PDF)", "58 mm (PDF)", "80 mm (texto)", "58 mm (texto)"]
        if self.ven.datos_negocio()["ticket_ancho"] == 58:
            opciones = opciones[1:2] + opciones[0:1] + opciones[3:4] + opciones[2:3]
        eleccion, ok = QInputDialog.getItem(self, "Ticket", "Formato del ticket:", opciones, 0, False)
        if ok:
            self._guardar_ticket(folio, int(eleccion[:2]), "txt" if "texto" in eleccion else "pdf")

    @seguro
    def nota(self, tipo: str) -> None:
        folio = self._pedir_folio(tipo)
        if folio is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar nota de venta", str(self.app.rutas.salidas / f"nota_{folio:06d}.pdf"),
                                              "PDF (*.pdf)")
        if ruta:
            self.ven.nota_pdf(folio, ruta)
            if confirmar(self, "Nota guardada. ¿Abrirla ahora?"):
                abrir_ruta(ruta)

    @seguro
    def cancelar(self, tipo: str) -> None:
        folio = self._pedir_folio(tipo)
        if folio is None:
            return
        v = self.ven.obtener(folio)
        if not confirmar(self, f"¿Cancelar la venta {v.folio_texto} por ${v.total:,.2f}?\n"
                               "Las piezas regresarán al inventario (de los productos controlados).", "Cancelar venta"):
            return
        try:
            self.ven.cancelar(folio)
        except ErrorVenta as e:
            if "ya se exportó" not in str(e):
                raise
            if not confirmar(self, f"{e}\n\n¿Cancelarla de todos modos (ya lo revisaste con tu contador)?",
                             "Venta ya exportada"):
                return
            self.ven.cancelar(folio, forzar=True)
        self.refrescar()

    # --------------------------------------------------- exportar para facturar
    def _mostrar_exportacion(self, r) -> None:
        if r.vacio:
            return avisar(self, "No hay nada pendiente por exportar.")
        texto = f"{r.ventas} venta(s), total ${r.total:,.2f}.\n\nArchivos:\n" + "\n".join(f"• {a}" for a in r.archivos)
        if r.advertencias:
            texto += "\n\nAdvertencias:\n" + "\n".join(f"⚠ {a}" for a in r.advertencias[:8])
        pendientes = getattr(r, "pendientes_pago", None) or []
        if pendientes:
            texto += "\n\nCon pago pendiente:\n" + "\n".join(
                f"• {p['folio_texto']} {p['cliente'] or ''}: saldo ${p['saldo']:,.2f}" + (f" (promesa {p['fecha_promesa']})" if p["fecha_promesa"] else "")
                for p in pendientes[:10])
        if confirmar(self, texto + "\n\n¿Abrir el primer archivo?", "Exportación lista"):
            abrir_ruta(r.archivos[0])
        if pendientes and confirmar(self, "Algunas facturas todavía tienen pago pendiente. ¿Quieres corregir sus fechas o registrar pagos ahora?",
                                    "Pagos pendientes"):
            self._abrir_pagos()

    def _abrir_pagos(self) -> None:
        from .pagos import PaginaPagos
        d = QDialog(self)
        d.setWindowTitle("Pagos pendientes")
        d.resize(900, 520)
        lay = QVBoxLayout(d)
        pag = PaginaPagos(self.app)
        lay.addWidget(pag)
        pag.refrescar()
        d.exec()

    def _pedir_salida(self, titulo: str, nombre: str):
        formato, ok = QInputDialog.getItem(self, titulo, "Formato:", ["xlsx (Excel)", "csv", "json"], 0, False)
        if not ok:
            return None
        formato = formato.split()[0]
        ruta, _ = QFileDialog.getSaveFileName(self, titulo, str(self.app.rutas.salidas / f"{nombre}_{date.today():%Y%m%d}"),
                                              "Archivo (*)")
        return (ruta, formato) if ruta else None

    @seguro
    def exportar_facturas(self) -> None:
        pend = self.app.facturacion.resumen_pendiente()["factura"]
        opciones = ["Solo las pendientes por exportar", "Todas las facturas (volver a exportar, sin límite)"]
        if not pend["ventas"]:
            opciones = opciones[1:]
        modo, ok = QInputDialog.getItem(self, "Exportar facturas", "¿Qué exportar?", opciones, 0, False)
        if not ok:
            return
        todas = modo.startswith("Todas")
        salida = self._pedir_salida("Exportar facturas", "facturas")
        if salida:
            marcar = confirmar(self, "¿Registrar esta exportación? (las ventas quedan marcadas como «ya exportadas»; "
                                     "puedes volver a exportarlas cuantas veces quieras)")
            self._mostrar_exportacion(self.app.facturacion.exportar_facturas(salida[0], salida[1], solo_pendientes=not todas, marcar=marcar))
            self.refrescar()

    @seguro
    def exportar_publico(self) -> None:
        pend = self.app.facturacion.resumen_pendiente()["publico"]
        if not pend["ventas"]:
            return avisar(self, "No hay ventas de público general pendientes de corte.")
        salida = self._pedir_salida("Exportar corte de público general", "publico_general")
        if salida:
            marcar = confirmar(self, f"{pend['ventas']} venta(s) por ${pend['total']:,.2f}.\n¿Registrar el corte? "
                                     "(esas ventas ya no saldrán la próxima vez; puedes deshacer el corte)")
            self._mostrar_exportacion(self.app.facturacion.exportar_publico_general(salida[0], salida[1], marcar_corte=marcar))
            self.refrescar()

    @seguro
    def ver_cortes(self) -> None:
        cortes = self.app.facturacion.cortes()
        if not cortes:
            return avisar(self, "Aún no hay cortes.")
        opciones = [f"Corte {c['id']}: {c['desde']} a {c['hasta']} — {c['ventas']} ventas, ${c['total']:,.2f}" for c in cortes]
        eleccion, ok = QInputDialog.getItem(self, "Cortes hechos", "Elige uno para DESHACERLO (sus ventas volverán a "
                                                                  "salir como pendientes):", opciones, 0, False)
        if ok and confirmar(self, f"¿Deshacer «{eleccion}»?"):
            self.app.facturacion.deshacer_corte(cortes[opciones.index(eleccion)]["id"])
            self.refrescar()

    @seguro
    def datos_negocio(self) -> None:
        d = DialogoNegocio(self, self.ven.datos_negocio())
        if d.exec() == QDialog.Accepted:
            self.ven.guardar_datos_negocio(**d.valores())
