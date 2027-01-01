"""Pestañas de Inventario: «Pedidos realizados» e «Ingreso de pedidos» (cotejo de lo que llega contra lo que se pidió)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from ..escaneo import mostrar_mensaje, pitar
from ..util import DERECHA, avisar, celda, celda_existencia, confirmar, con_nota, fila_seleccionada, pintar, seguro, tabla

SIN_PEDIDO = "— Sin pedido (ingreso libre) —"


def _combo_proveedores(app) -> QComboBox:
    c = QComboBox()
    c.addItem("(sin proveedor)", None)
    for p in app.proveedores.listar():
        c.addItem(p["nombre"], p["id"])
    return c


class DialogoDetallePedido(QDialog):
    def __init__(self, parent, app, oid: int):
        super().__init__(parent)
        self.app = app
        self.oid = oid
        o = app.recepciones.orden(oid)
        self.setWindowTitle(f"Pedido #{oid} — {o['etiqueta']}")
        self.resize(760, 560)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b>Pedido #{oid}</b> · {o['proveedor'] or 'sin proveedor'} · {o['fecha'][:16]} · <b>{o['etiqueta']}</b>"
                           + (f"<br><i>{o['nota']}</i>" if o["nota"] else "")))
        t = tabla(["Código", "Producto", "Pedidas", "Recibidas", "Faltan", "De más", "En existencia"])
        t.setColumnWidth(1, 280)
        for r in o["renglones"]:
            i = t.rowCount()
            t.insertRow(i)
            cs = [celda(r["codigo"]), celda(r["descripcion"] + ("  (NO estaba pedido)" if r["no_pedido"] else "")), celda(r["pedida"], DERECHA),
                  celda(r["recibida"], DERECHA), celda(r["faltan"], DERECHA), celda(r["de_mas"], DERECHA)]
            rol = "agotado" if r["faltan"] and o["con_faltante"] else ("aviso" if r["de_mas"] else None)
            for j, c in enumerate(cs):
                if rol:
                    pintar(c, rol)
                t.setItem(i, j, c)
            t.setItem(i, 6, celda_existencia(app.inventario.existencia(r["codigo"])))
        v.addWidget(t, 1)
        v.addWidget(QLabel("<b>Registro (log) del pedido</b>"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlainText("\n".join(f"{x['fecha'][:16]}  {x['detalle']}" for x in reversed(app.recepciones.log(oid, 300))) or "(sin movimientos)")
        v.addWidget(self.log, 1)
        b = QHBoxLayout()
        if o["faltan_total"] and o["estado"] == "abierta":
            bt = QPushButton("Copiar recordatorio para el proveedor")
            bt.clicked.connect(self._copiar)
            b.addWidget(bt)
        b.addStretch(1)
        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        b.addWidget(cerrar)
        v.addLayout(b)

    def _copiar(self) -> None:
        QApplication.clipboard().setText(self.app.recepciones.texto_recordatorio(self.oid))
        avisar(self, "Mensaje copiado: pégalo en WhatsApp o correo.")


class DialogoNuevoPedido(QDialog):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.setWindowTitle("Crear pedido con la lista de pedidos")
        self.resize(420, 200)
        v = QVBoxLayout(self)
        n = len(app.inventario.pedidos())
        v.addWidget(QLabel(f"Se convertirán en pedido los {sum(1 for p in app.inventario.pedidos() if p['estado'] == 'pendiente')} producto(s) "
                           f"pendientes de la lista ({n} en total) con la cantidad sugerida."))
        self.prov = _combo_proveedores(app)
        v.addWidget(QLabel("Proveedor:"))
        v.addWidget(self.prov)
        self.nota = QLineEdit()
        self.nota.setPlaceholderText("Nota (opcional)")
        v.addWidget(self.nota)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)


class TabPedidosRealizados(QWidget):
    def __init__(self, app, al_cambiar=None):
        super().__init__()
        self.app = app
        self.al_cambiar = al_cambiar or (lambda: None)
        v = QVBoxLayout(self)
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        v.addWidget(self.lbl)
        self.t = tabla(["#", "Fecha", "Proveedor", "Productos", "Faltan", "Estado"])
        self.t.setColumnWidth(2, 240)
        self.t.doubleClicked.connect(lambda *_: self.detalle())
        v.addWidget(self.t, 1)
        b = QHBoxLayout()
        for texto, fn, prim in (("Crear pedido con la lista de pedidos…", self.crear, True), ("Ver detalle y registro…", self.detalle, False),
                                ("Recordatorios para proveedores…", self.recordatorios, False),
                                ("Cerrar con faltante", self.cerrar, False), ("Cancelar pedido", self.cancelar, False)):
            btn = QPushButton(texto)
            if prim:
                btn.setObjectName("primario")
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        self.refrescar()

    def refrescar(self) -> None:
        rec = self.app.recepciones
        ords = rec.ordenes()
        self.t.setRowCount(0)
        for o in ords:
            i = self.t.rowCount()
            self.t.insertRow(i)
            cs = [celda(o["id"], DERECHA, dato=o["id"]), celda(o["fecha"][:16]), celda(o["proveedor"] or "—"), celda(o["lineas"], DERECHA),
                  celda(o["faltan_total"], DERECHA), celda(o["etiqueta"])]
            for j, c in enumerate(cs):
                if o["etiqueta"] == "FALTÓ MATERIAL":
                    pintar(c, "agotado")
                elif o["etiqueta"] == "Completo":
                    pintar(c, "ok")
                elif o["estado"] == "abierta":
                    pintar(c, "info")
                self.t.setItem(i, j, c)
        faltan = rec.recordatorios()
        if faltan:
            mostrar_mensaje(self.lbl, "agotado", f"⚠ {len(faltan)} pedido(s) con material que FALTÓ: recuerda al proveedor que lo surta.")
        else:
            mostrar_mensaje(self.lbl, "ok", "Sin material faltante con los proveedores.")

    def _id(self):
        f = fila_seleccionada(self.t)
        return self.t.item(f, 0).data(Qt.UserRole) if f is not None else None

    @seguro
    def crear(self) -> None:
        d = DialogoNuevoPedido(self, self.app)
        if d.exec() == QDialog.Accepted:
            oid = self.app.recepciones.orden_desde_lista(d.prov.currentData(), nota=d.nota.text())
            self.refrescar()
            self.al_cambiar()
            avisar(self, f"Pedido #{oid} creado. Cuando llegue la mercancía, regístrala en «Ingreso de pedidos».")

    @seguro
    def detalle(self) -> None:
        oid = self._id()
        if oid is None:
            return avisar(self, "Selecciona un pedido.")
        DialogoDetallePedido(self, self.app, oid).exec()

    @seguro
    def recordatorios(self) -> None:
        recs = self.app.recepciones.recordatorios()
        if not recs:
            return avisar(self, "No hay material pendiente con los proveedores.")
        d = QDialog(self)
        d.setWindowTitle("Recordar al proveedor")
        d.resize(560, 420)
        v = QVBoxLayout(d)
        ed = QPlainTextEdit()
        ed.setReadOnly(True)
        ed.setPlainText("\n\n".join(f"— Pedido #{r['orden_id']} · {r['proveedor']} · tel. {r['telefono'] or '-'} · {r['email'] or '-'}\n{r['texto']}" for r in recs))
        v.addWidget(ed)
        bt = QPushButton("Copiar todo")
        bt.clicked.connect(lambda: QApplication.clipboard().setText(ed.toPlainText()))
        v.addWidget(bt)
        d.exec()

    @seguro
    def cerrar(self) -> None:
        oid = self._id()
        if oid is None:
            return avisar(self, "Selecciona un pedido.")
        if confirmar(self, f"¿Dar por cerrado el pedido #{oid} aunque falte material? Dejará de recordarse al proveedor."):
            self.app.recepciones.cerrar_orden(oid, "cerrado desde la pantalla")
            self.refrescar()

    @seguro
    def cancelar(self) -> None:
        oid = self._id()
        if oid is None:
            return avisar(self, "Selecciona un pedido.")
        if confirmar(self, f"¿Cancelar el pedido #{oid}? (solo si aún no llegó nada)"):
            self.app.recepciones.cancelar_orden(oid, "cancelado desde la pantalla")
            self.refrescar()
            self.al_cambiar()


class TabIngresoPedidos(QWidget):
    """Captura lo que llegó (escaneando o tecleando) y lo coteja con el pedido elegido antes de guardar."""

    def __init__(self, app, al_cambiar=None):
        super().__init__()
        self.app = app
        self.al_cambiar = al_cambiar or (lambda: None)
        self.llegan: dict[str, int] = {}          # código -> piezas que llegan en ESTE ingreso (aún sin guardar)
        v = QVBoxLayout(self)
        sel = QHBoxLayout()
        sel.addWidget(QLabel("<b>¿A qué pedido corresponde?</b>"))
        self.cb = QComboBox()
        self.cb.currentIndexChanged.connect(self._cambio_pedido)
        sel.addWidget(self.cb, 1)
        v.addLayout(sel)
        esc = QHBoxLayout()
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("Escanea o teclea el producto que llegó: cada lectura suma +1 a este ingreso…")
        self.ed.returnPressed.connect(self.leer)
        esc.addWidget(QLabel("<b>Escanear:</b>"))
        esc.addWidget(self.ed, 1)
        v.addLayout(esc)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        self.t = tabla(["Código", "Producto", "Llega ahora", "Pedidas", "Ya recibidas", "Quedarían faltando", "Observación", "En existencia"])
        self.t.setColumnWidth(1, 260)
        self.t.doubleClicked.connect(lambda *_: self.cambiar_cantidad())
        v.addWidget(self.t, 1)
        self.nota = QLineEdit()
        self.nota.setPlaceholderText("Nota de la recepción (factura, remisión, quién entregó…)")
        v.addWidget(self.nota)
        b = QHBoxLayout()
        for texto, fn, prim in (("Confirmar ingreso", self.confirmar_ingreso, True), ("Cambiar cantidad…", self.cambiar_cantidad, False),
                                ("Quitar renglón", self.quitar, False), ("Vaciar captura", self.vaciar, False)):
            btn = QPushButton(texto)
            if prim:
                btn.setObjectName("primario")
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        self.refrescar()

    # ---------------------------------------------------------------- estado
    def _orden_id(self):
        return self.cb.currentData()

    def refrescar(self) -> None:
        actual = self._orden_id()
        self.cb.blockSignals(True)
        self.cb.clear()
        self.cb.addItem(SIN_PEDIDO, None)
        for o in self.app.recepciones.ordenes(solo_pendientes=True):
            self.cb.addItem(f"Pedido #{o['id']} · {o['proveedor'] or 'sin proveedor'} · {o['fecha'][:10]} · {o['etiqueta']}", o["id"])
        i = self.cb.findData(actual)
        self.cb.setCurrentIndex(max(i, 0))
        self.cb.blockSignals(False)
        self._pintar()

    def _cambio_pedido(self, *_):
        self._pintar()

    def _pintar(self) -> None:
        oid = self._orden_id()
        orden = self.app.recepciones.orden(oid) if oid else None
        base = {r["codigo"]: r for r in orden["renglones"]} if orden else {}
        codigos = list(base) + [c for c in self.llegan if c not in base]
        self.t.setRowCount(0)
        for cod in codigos:
            r = base.get(cod)
            ahora_ = self.llegan.get(cod, 0)
            pedida = r["pedida"] if r else None
            ya = r["recibida"] if r else None
            if orden is None:
                obs, rol, falta = "Ingreso sin pedido", None, ""
            elif r is None:
                obs, rol, falta = "NO ESTABA EN EL PEDIDO: se agrega y queda anotado", "aviso", ""
            else:
                total = ya + ahora_
                falta = max(pedida - total, 0)
                if pedida == 0:
                    obs, rol = "No pedido (llegó antes)", "aviso"
                elif total > pedida:
                    obs, rol = f"Llegan {total - pedida} DE MÁS", "aviso"
                elif falta:
                    obs, rol = ("FALTA" if ahora_ == 0 else "Faltaría material"), ("agotado" if ahora_ == 0 else "bajo")
                else:
                    obs, rol = "Completo", "ok"
            i = self.t.rowCount()
            self.t.insertRow(i)
            cs = [celda(cod, dato=cod), celda(self.app.inventario.descripcion(cod)), celda(ahora_, DERECHA),
                  celda("" if pedida is None else pedida, DERECHA), celda("" if ya is None else ya, DERECHA),
                  celda(falta, DERECHA), celda(obs)]
            for j, c in enumerate(cs):
                if rol:
                    pintar(c, rol)
                self.t.setItem(i, j, c)
            self.t.setItem(i, 7, celda_existencia(self.app.inventario.existencia(cod)))

    # ---------------------------------------------------------------- captura
    @seguro
    def leer(self) -> None:
        texto = self.ed.text().strip()
        if not texto:
            return
        self.ed.clear()
        r = self.app.codigos_externos.resolver(texto)
        if not r.reconocido:
            pitar()
            return mostrar_mensaje(self.msg, "error", "✗ " + (r.mensaje or "código no reconocido"))
        cod = r.codigo_interno
        self.llegan[cod] = self.llegan.get(cod, 0) + 1
        oid = self._orden_id()
        extra = ""
        if oid and not any(x["codigo"] == cod for x in self.app.recepciones.orden(oid)["renglones"]):
            extra = "  ·  ⚠ no estaba en el pedido"
        mostrar_mensaje(self.msg, "aviso" if extra else "ok", f"✓ {r.descripcion or cod} ({cod}): {self.llegan[cod]} en este ingreso{extra}")
        self._pintar()

    def _codigo_sel(self):
        f = fila_seleccionada(self.t)
        return self.t.item(f, 0).data(Qt.UserRole) if f is not None else None

    def cambiar_cantidad(self) -> None:
        cod = self._codigo_sel()
        if not cod:
            return avisar(self, "Selecciona un renglón.")
        n, ok = QInputDialog.getInt(self, "Cantidad que llegó", f"{cod} — piezas que llegan en este ingreso:", self.llegan.get(cod, 0), 0, 1_000_000)
        if ok:
            if n:
                self.llegan[cod] = n
            else:
                self.llegan.pop(cod, None)
            self._pintar()

    def quitar(self) -> None:
        cod = self._codigo_sel()
        if cod:
            self.llegan.pop(cod, None)
            self._pintar()

    def vaciar(self) -> None:
        self.llegan.clear()
        self._pintar()

    @seguro
    def confirmar_ingreso(self) -> None:
        if not self.llegan:
            return avisar(self, "Escanea o captura al menos un producto que haya llegado.")
        oid = self._orden_id()
        r = con_nota(self, self.app, lambda n: self.app.recepciones.registrar_llegada(list(self.llegan.items()), oid, self.nota.text(), n))
        if r is None:
            return
        self.llegan.clear()
        self.nota.clear()
        partes = [f"Recepción #{r['recepcion_id']} guardada: {sum(x['cantidad'] for x in r['lineas'])} pieza(s)."]
        if r["de_mas"]:
            partes.append("Llegaron de más: " + ", ".join(f"{x['codigo']} (+{x['de_mas']})" for x in r["de_mas"]) + " (anotado en el registro).")
        if r["faltantes"]:
            partes.append("⚠ FALTÓ material: " + ", ".join(f"{x['codigo']} ({x['faltan']})" for x in r["faltantes"])
                          + ". El pedido sigue abierto: recuérdalo al proveedor.")
        if r["completa"]:
            partes.append("✓ Pedido completo.")
        if r["alertas"]:
            partes.append("Aún por debajo del mínimo: " + "; ".join(r["alertas"]))
        self.refrescar()
        self.al_cambiar()
        avisar(self, "\n".join(partes), "Ingreso registrado")
