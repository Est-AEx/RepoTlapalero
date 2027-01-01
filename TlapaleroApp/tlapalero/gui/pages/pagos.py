"""Página: pagos pendientes — lo que deben los clientes (ventas a cuenta, contra entrega, paga después) y lo que se le debe a los proveedores."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QInputDialog, QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from ...core.ventas import ESTADOS_PAGO, ETIQUETAS_PAGO, FORMAS_PAGO
from ..util import DERECHA, avisar, celda, confirmar, fila_seleccionada, pintar, seguro, tabla

ESTADO_PROV = {"sin_costo": "Sin costo anotado", "pendiente": "Pendiente", "parcial": "Pago parcial", "pagado": "Pagado"}


def _dinero(x) -> str:
    return "—" if x is None else f"${x:,.2f}"


def _pedir_pago(parent, titulo: str, maximo: float, metodo_defecto: str):
    monto, ok = QInputDialog.getDouble(parent, titulo, f"Monto del pago (pendiente: {_dinero(maximo)}):", maximo, 0.01, 100_000_000, 2)
    if not ok:
        return None
    metodos = [ETIQUETAS_PAGO[m] for m in FORMAS_PAGO]
    et, ok = QInputDialog.getItem(parent, titulo, "Forma de pago:", metodos, FORMAS_PAGO.index(metodo_defecto), False)
    if not ok:
        return None
    nota, _ = QInputDialog.getText(parent, titulo, "Nota (opcional):")
    return monto, FORMAS_PAGO[metodos.index(et)], nota


class PaginaPagos(QWidget):
    titulo = "Pagos pendientes"

    def __init__(self, app):
        super().__init__()
        self.app = app
        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Pagos pendientes</h2>"))
        self.resumen = QLabel()
        raiz.addWidget(self.resumen)
        self.pestanas = QTabWidget()
        raiz.addWidget(self.pestanas, 1)

        # ---- clientes
        w = QWidget()
        v = QVBoxLayout(w)
        self.t_cli = tabla(["Folio", "Fecha de venta", "Cliente", "Entrega", "Estado", "Total", "Pagado", "Saldo", "Promesa de pago"])
        h = self.t_cli.horizontalHeader()
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        v.addWidget(self.t_cli, 1)
        b = QHBoxLayout()
        for texto, fn in (("Registrar pago…", self.pago_cliente), ("Corregir fecha / estado…", self.editar_cliente),
                          ("Ver detalle…", self.detalle_cliente), ("Anular un pago… (root)", self.anular_pago_cliente)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        self.pestanas.addTab(w, "Clientes nos deben")

        # ---- proveedores
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        self.t_prov = tabla(["Pedido", "Fecha", "Proveedor", "Recibido / pedido", "Faltan", "Costo", "Pagado", "Saldo", "Estado", "Pago aprox."])
        self.t_prov.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        v2.addWidget(self.t_prov, 1)
        b2 = QHBoxLayout()
        for texto, fn in (("Costo y fecha de pago…", self.costo_pedido), ("Registrar pago…", self.pago_pedido),
                          ("Ver detalle…", self.detalle_pedido)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b2.addWidget(btn)
        self.chk_todos = QPushButton("Mostrar también los pagados")
        self.chk_todos.setCheckable(True)
        self.chk_todos.toggled.connect(lambda *_: self.refrescar())
        b2.addWidget(self.chk_todos)
        b2.addStretch(1)
        v2.addLayout(b2)
        self.pestanas.addTab(w2, "Debemos a proveedores")
        self._cli, self._prov = [], []

    # ------------------------------------------------------------------ datos
    def refrescar(self) -> None:
        c = self.app.pagos.deudas_clientes()
        p = self.app.pagos.deudas_proveedores(solo_pendientes=not self.chk_todos.isChecked())
        self._cli, self._prov = c["registros"], p["registros"]
        self.resumen.setText(f"Clientes nos deben <b>{_dinero(c['total'])}</b> (vencido: {_dinero(c['vencido'])}).   "
                             f"Debemos a proveedores <b>{_dinero(p['total'])}</b>"
                             + (f" ({p['sin_costo']} pedido(s) sin costo anotado)." if p["sin_costo"] else "."))
        self.t_cli.setRowCount(len(self._cli))
        for i, r in enumerate(self._cli):
            fila = [celda(r["folio_texto"], dato=r["folio"]), celda(r["fecha"][:16]), celda(r["cliente"] or "—"),
                    celda("Domicilio" if r["entrega"] == "domicilio" else "Mostrador"), celda(ESTADOS_PAGO.get(r["estado_pago"], r["estado_pago"])),
                    celda(_dinero(r["total"]), DERECHA), celda(_dinero(r["pagado"]), DERECHA), celda(_dinero(r["saldo"]), DERECHA),
                    celda((r["fecha_promesa"] or "sin fecha") + ("  ¡VENCIDO!" if r["vencido"] else ""))]
            for j, it in enumerate(fila):
                self.t_cli.setItem(i, j, it)
            if r["vencido"]:
                pintar(self.t_cli.item(i, 8), "error")
        self.t_prov.setRowCount(len(self._prov))
        for i, r in enumerate(self._prov):
            fila = [celda(f"#{r['orden_id']}", dato=r["orden_id"]), celda(r["fecha_pedido"][:10]), celda(r["proveedor"] or "—"),
                    celda(f"{r['recibido']} / {r['pedido']}", DERECHA), celda(r["faltan"], DERECHA), celda(_dinero(r["costo_total"]), DERECHA),
                    celda(_dinero(r["pagado"]), DERECHA), celda(_dinero(r["saldo"]), DERECHA),
                    celda(ESTADO_PROV.get(r["estado_pago"], r["estado_pago"])),
                    celda((r["fecha_pago_aprox"] or "—") + ("  ¡VENCIDO!" if r["vencido"] else ""))]
            for j, it in enumerate(fila):
                self.t_prov.setItem(i, j, it)
            if r["vencido"]:
                pintar(self.t_prov.item(i, 9), "error")

    def _sel(self, t, lista, clave):
        fila = fila_seleccionada(t)
        if fila is None:
            avisar(self, "Selecciona un renglón de la tabla.")
            return None
        return next(r for r in lista if r[clave] == t.item(fila, 0).data(Qt.UserRole))

    # ---------------------------------------------------------------- clientes
    @seguro
    def pago_cliente(self) -> None:
        r = self._sel(self.t_cli, self._cli, "folio")
        if r is None:
            return
        datos = _pedir_pago(self, f"Pago de la venta {r['folio_texto']}", r["saldo"], "efectivo")
        if datos:
            v = self.app.ventas.registrar_pago(r["folio"], *datos)
            avisar(self, "Venta liquidada." if not v.saldo else f"Pago registrado. Saldo pendiente: {_dinero(v.saldo)}")
            self.refrescar()

    @seguro
    def editar_cliente(self) -> None:
        r = self._sel(self.t_cli, self._cli, "folio")
        if r is None:
            return
        fecha, ok = QInputDialog.getText(self, "Fecha prometida de pago", "Fecha aproximada (AAAA-MM-DD):", text=r["fecha_promesa"] or "")
        if not ok:
            return
        estados = [ESTADOS_PAGO[k] for k in ESTADOS_PAGO if k != "pagado"]
        llaves = [k for k in ESTADOS_PAGO if k != "pagado"]
        et, ok = QInputDialog.getItem(self, "Estado del pago", "Estado:", estados, llaves.index(r["estado_pago"]), False)
        if ok:
            self.app.ventas.actualizar_pendiente(r["folio"], fecha_promesa=fecha.strip() or None, estado_pago=llaves[estados.index(et)])
            self.refrescar()

    @seguro
    def detalle_cliente(self) -> None:
        r = self._sel(self.t_cli, self._cli, "folio")
        if r is None:
            return
        pagos = "\n".join(f"  {p['fecha'][:16]}  {_dinero(p['monto'])}  {p['metodo']}  {p['nota']}" for p in r["pagos"]) or "  (sin pagos todavía)"
        avisar(self, f"Venta {r['folio_texto']} del {r['fecha'][:16]}\nCliente: {r['cliente']}"
                     + (f"\nSubrogado: {r['subrogado']}" if r["subrogado"] else "")
                     + f"\nTotal {_dinero(r['total'])} · pagado {_dinero(r['pagado'])} · saldo {_dinero(r['saldo'])}\n"
                       f"Promesa de pago: {r['fecha_promesa'] or 'sin fecha'}"
                     + ("\nYa se exportó para facturar" if r["exportada"] else "") + f"\n\nPagos:\n{pagos}", "Detalle")

    @seguro
    def anular_pago_cliente(self) -> None:
        r = self._sel(self.t_cli, self._cli, "folio")
        if r is None:
            return
        v = self.app.ventas.obtener(r["folio"])
        if not v.pagos:
            return avisar(self, "Esa venta no tiene pagos por anular.")
        op = [f"{p['fecha'][:16]}  {_dinero(p['monto'])}  {p['metodo']}" for p in v.pagos]
        et, ok = QInputDialog.getItem(self, "Anular pago", "¿Cuál pago se registró por error?", op, len(op) - 1, False)
        if ok and confirmar(self, "El pago no se borra: queda marcado como anulado. ¿Continuar?"):
            self.app.ventas.anular_pago(v.pagos[op.index(et)]["id"], "anulado desde Pagos pendientes")
            self.refrescar()

    # --------------------------------------------------------------- proveedores
    @seguro
    def costo_pedido(self) -> None:
        r = self._sel(self.t_prov, self._prov, "orden_id")
        if r is None:
            return
        costo, ok = QInputDialog.getDouble(self, "Costo del pedido", "Costo total del pedido ($):", r["costo_total"] or 0, 0, 1_000_000_000, 2)
        if not ok:
            return
        fecha, ok = QInputDialog.getText(self, "Fecha aproximada de pago", "Fecha aproximada (AAAA-MM-DD, vacío si no la sabes):",
                                         text=r["fecha_pago_aprox"] or "")
        if ok:
            self.app.pagos.fijar_costo(r["orden_id"], costo, fecha.strip() or None)
            self.refrescar()

    @seguro
    def pago_pedido(self) -> None:
        r = self._sel(self.t_prov, self._prov, "orden_id")
        if r is None:
            return
        if r["costo_total"] is None:
            return avisar(self, "Primero anota el costo del pedido («Costo y fecha de pago…»).")
        if not r["saldo"]:
            return avisar(self, "Ese pedido ya está pagado.")
        datos = _pedir_pago(self, f"Pago del pedido #{r['orden_id']}", r["saldo"], "transferencia")
        if datos:
            self.app.pagos.pagar_orden(r["orden_id"], *datos)
            self.refrescar()

    @seguro
    def detalle_pedido(self) -> None:
        r = self._sel(self.t_prov, self._prov, "orden_id")
        if r is None:
            return
        renglones = "\n".join(f"  {x['codigo']}: pedidas {x['pedida']}, recibidas {x['recibida']}, faltan {x['faltan']}" for x in r["renglones"])
        pagos = "\n".join(f"  {p['fecha'][:16]}  {_dinero(p['monto'])}  {p['metodo']}  {p['nota']}" for p in r["pagos"]) or "  (sin pagos)"
        avisar(self, f"Pedido #{r['orden_id']} a {r['proveedor'] or '—'} — {r['etiqueta_pedido']}\nPedido el {r['fecha_pedido'][:16]}\n"
                     f"Llegadas: {', '.join(x[:16] for x in r['fechas_recepcion']) or 'ninguna'}\n\nMaterial:\n{renglones}\n\n"
                     f"Costo {_dinero(r['costo_total'])} · pagado {_dinero(r['pagado'])} · saldo {_dinero(r['saldo'])}\n"
                     f"Pago aproximado: {r['fecha_pago_aprox'] or '—'}\n\nPagos:\n{pagos}", "Detalle del pedido")
