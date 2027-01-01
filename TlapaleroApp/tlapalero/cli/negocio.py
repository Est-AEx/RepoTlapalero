"""Consola: inventario con alertas y pedidos, ventas y facturas."""
from __future__ import annotations

from datetime import date
from typing import Iterable

from ..core.inventario import Alerta, ErrorInventario, ErrorNotaRequerida
from ..core.ventas import FORMAS_PAGO, ErrorVenta


class MenuNegocio:
    def __init__(self, menu):
        """``menu`` es el MenuPrincipal (se reutilizan su consola, su tabla y su decorador ``seguro``)."""
        self.m = menu
        self.app = menu.app
        self.io = menu.io
        self.inv = menu.app.inventario
        self.ven = menu.app.ventas

    # ---------------------------------------------------------------- avisos
    def mostrar_alertas(self, alertas: Iterable[Alerta], titulo: str = "ALERTA DE INVENTARIO") -> None:
        alertas = list(alertas)
        if not alertas:
            return
        self.io.decir("\n  " + "!" * 58)
        self.io.decir(f"  ⚠  {titulo}: {len(alertas)} producto(s) agregado(s) a la lista de pedidos")
        for a in alertas:
            self.io.decir(f"     • {a.texto}  → pedir {a.cantidad_sugerida}")
        self.io.decir("  " + "!" * 58)

    def aviso_inicio(self) -> None:
        n = len(self.inv.alertas())
        if n:
            self.io.decir(f"\n  ⚠  Hay {n} producto(s) agotados o por agotarse (menú 17 → Lista de pedidos).")

    # ------------------------------------------------------------ inventario
    def menu_inventario(self) -> None:
        self.io.menu("INVENTARIO Y PEDIDOS", [
            ("Ver inventario", self.ver_inventario),
            ("Dar de alta un producto / registrar conteo", self.alta),
            ("Entrada o salida de mercancía", self.ajuste),
            ("Cambiar el mínimo de un producto", self.minimo_producto),
            ("Definir el mínimo global", self.minimo_global),
            ("Lista de pedidos (agotados y por agotarse)", self.ver_pedidos),
            ("Editar un pedido (cantidad / marcar como pedido / quitar)", self.editar_pedido),
            ("Recibir mercancía de un pedido (rápido, por producto)", self.recibir),
            ("Pedidos realizados a proveedores (ver / crear / cerrar)", self.pedidos_realizados),
            ("Ingreso de pedidos (cotejar lo que llegó; con o sin pedido)", self.ingreso),
            ("Recordatorios para proveedores (material que faltó)", self.recordatorios),
            ("Exportar la lista de pedidos a CSV", self.exportar_pedidos),
            ("Historial de movimientos de un producto", self.historial),
            ("Editar la nota de un producto", self.editar_nota),
            ("Sugerencias de stock (mínimo y gran venta según tus ventas)", self.sugerencias),
        ])

    # ------------------------------------------------------- nota de producto
    def pedir_notas(self, error: ErrorNotaRequerida) -> dict[str, str]:
        """Pide, una por una, la nota de producto de cada código que la necesita (obligatoria, se pide una sola vez)."""
        self.io.decir("\n  NOTA DE PRODUCTO: entra al inventario un producto nuevo o agotado. Anota algo importante\n"
                      "  (p. ej. «pedido por Juan, guardado en la caja A del mueble B»).")
        return {c: self.io.preguntar(f"  Nota para {self.inv.descripcion(c)} ({c})", obligatorio=True)
                for c in error.codigos}

    def con_nota(self, llamar):
        """Ejecuta ``llamar(notas)`` (``notas`` = {código: nota}); si falta alguna nota, la pide y repite."""
        try:
            return llamar({})
        except ErrorNotaRequerida as e:
            return llamar(self.pedir_notas(e))

    def editar_nota(self) -> None:
        self._seguro(self._editar_nota)

    def _editar_nota(self) -> None:
        codigo = self._codigo()
        if not self.inv.controlado(codigo):
            raise ErrorInventario(f"{codigo} no está en el inventario; dalo de alta primero")
        self.io.decir(f"  {self.inv.descripcion(codigo)}\n  Nota actual: {self.inv.nota_de(codigo) or '(sin nota)'}")
        self.inv.fijar_nota(codigo, self.io.preguntar("Nota nueva (Enter = dejarla vacía)"))
        self.io.decir("  ✓ Guardada.")
        self.io.pausa()

    def _codigo(self, texto: str = "Código (4 caracteres)") -> str:
        return self.io.preguntar(texto, obligatorio=True).upper()

    def ver_inventario(self) -> None:
        solo = self.io.confirmar("¿Solo agotados y por agotarse?", False)
        filas = self.inv.listar(solo_alertas=solo)
        self.io.titulo("INVENTARIO")
        if not filas:
            self.io.decir("  (sin productos)" if not solo else "  Todo en orden: nada por debajo del mínimo.")
            return self.io.pausa()
        marca = {"agotado": "AGOTADO", "bajo": "por agotarse", "ok": ""}
        self.m._tabla([[f["codigo"], f["descripcion"][:34], f["existencia"],
                        f"{f['minimo']}{'*' if f['minimo_propio'] else ''}", marca[f["nivel"]], f["nota"][:40]] for f in filas],
                      ["Código", "Producto", "Exist.", "Mín.", "Estado", "Nota"])
        self.io.decir(f"\n  * = mínimo propio del producto; los demás usan el global ({self.inv.minimo_global}).")
        self.io.pausa()

    def sugerencias(self) -> None:
        self._seguro(self._sugerencias)

    def _sugerencias(self) -> None:
        rep = self.m.app.reposicion
        ESTADO = {"subir": "subir mín.", "bajar": "bajar mín.", "igual": "igual", "sin_datos": "sin datos"}
        while True:
            filas = rep.sugerencias(solo_cambios=True)
            self.io.titulo("SUGERENCIAS DE STOCK")
            a = rep.ajustes()
            self.io.decir(f"  Nivel de servicio {int(a['servicio'] * 100)} % · tope de dinero "
                          f"{'sin tope' if not a['tope_dinero'] else '$' + format(a['tope_dinero'], ',.0f')} · entrega por omisión {a['entrega_dias']} días")
            if filas:
                self.m._tabla([[f["codigo"], f["descripcion"][:30], f["existencia"], f["minimo_actual"], f["minimo_sugerido"],
                                f["gran_venta"], f"{f['demanda_semanal']:.1f}", f["confianza"], ESTADO[f["estado"]]] for f in filas],
                              ["Código", "Producto", "Exist.", "Mín.", "Sugerido", "Gran venta", "Venta/sem", "Confianza", "Qué hacer"])
            else:
                self.io.decir("\n  Nada que cambiar por ahora (o todavía no hay ventas suficientes).")
            self.io.decir("\n  1. Aceptar todas las de confianza media o alta\n  2. Aceptar una (por código)\n  3. Ver por qué (una)\n"
                          "  4. Aceptar TODAS\n  5. Ajustes (servicio, tope, entrega)\n  0. Volver")
            op = self.io.preguntar("Elige", "0")
            if op == "0":
                return
            if op == "1":
                hechos = rep.aceptar(solo_confianza="media")
                self.io.decir(f"  ✓ {len(hechos)} producto(s) actualizados.")
            elif op == "2":
                hechos = rep.aceptar([self._codigo()])
                self.io.decir("  ✓ Actualizado." if hechos else "  Ese producto no tiene cambios que aceptar.")
            elif op == "3":
                r = rep.sugerencia(self._codigo())
                self.io.decir("  " + (r["razon"] if r else "Ese producto no está en el inventario."))
            elif op == "4":
                if self.io.confirmar(f"¿Cambiar el mínimo y la gran venta de {len(filas)} producto(s)?", False):
                    self.io.decir(f"  ✓ {len(rep.aceptar())} producto(s) actualizados.")
            elif op == "5":
                serv = self.io.preguntar("Nivel de servicio (0.80, 0.90, 0.95 o 0.98)", str(a["servicio"]))
                tope = self.io.preguntar("Tope de dinero por producto en pesos (0 = sin tope)", str(int(a["tope_dinero"])))
                ent = self.io.preguntar("Días de entrega por omisión", str(a["entrega_dias"]))
                rep.fijar_ajustes(float(serv), float(tope), int(ent))
                self.io.decir("  ✓ Ajustes guardados.")
            self.io.pausa()

    def alta(self) -> None:
        self._seguro(self._alta)

    def _alta(self) -> None:
        codigo = self._codigo()
        actual = self.inv.existencia(codigo)
        self.io.decir(f"  {self.inv.descripcion(codigo)}" + (f"  (existencia actual: {actual})" if actual is not None else ""))
        existencia = int(self.io.numero("Existencia contada", actual if actual is not None else 0, 0, entero=True))
        txt = self.io.preguntar("Mínimo propio (Enter = usar el global)")
        minimo = int(txt) if txt else None
        a = self.con_nota(lambda n: self.inv.registrar(codigo, existencia, minimo, nota=n.get(codigo, "")))
        self.io.decir("  ✓ Guardado.")
        self.mostrar_alertas([a] if a else [])
        self.io.pausa()

    def ajuste(self) -> None:
        self._seguro(self._ajuste)

    def _ajuste(self) -> None:
        codigo = self._codigo()
        if not self.inv.controlado(codigo):
            raise ErrorInventario(f"{codigo} no está en el inventario; dalo de alta primero")
        self.io.decir(f"  {self.inv.descripcion(codigo)}  (existencia: {self.inv.existencia(codigo)})")
        delta = int(self.io.numero("Piezas (positivo = entrada, negativo = salida)", entero=True))
        motivo = self.io.preguntar("Motivo", "ajuste")
        a = self.con_nota(lambda n: self.inv.ajustar(codigo, delta, motivo, nota=n.get(codigo, "")))
        self.io.decir(f"  ✓ Existencia ahora: {self.inv.existencia(codigo)}")
        self.mostrar_alertas([a] if a else [])
        self.io.pausa()

    def minimo_producto(self) -> None:
        self._seguro(self._minimo_producto)

    def _minimo_producto(self) -> None:
        codigo = self._codigo()
        txt = self.io.preguntar("Nuevo mínimo (Enter = volver al global)")
        a = self.inv.fijar_minimo(codigo, int(txt) if txt else None)
        self.io.decir("  ✓ Guardado.")
        self.mostrar_alertas([a] if a else [])
        self.io.pausa()

    def minimo_global(self) -> None:
        self._seguro(self._minimo_global)

    def _minimo_global(self) -> None:
        self.io.decir(f"  Mínimo global actual: {self.inv.minimo_global}")
        self.inv.fijar_minimo_global(int(self.io.numero("Nuevo mínimo global", self.inv.minimo_global, 0, entero=True)))
        self.io.decir("  ✓ Guardado (se reevaluó todo el inventario).")
        self.mostrar_alertas(self.inv.alertas(), "SITUACIÓN ACTUAL")
        self.io.pausa()

    def ver_pedidos(self) -> None:
        self.io.titulo("LISTA DE PEDIDOS")
        filas = self.inv.pedidos()
        if not filas:
            self.io.decir("  No hay productos por pedir.")
            return self.io.pausa()
        motivo = {"agotado": "AGOTADO", "por_agotarse": "por agotarse"}
        self.m._tabla([[p["codigo"], p["descripcion"][:34], p["existencia"], p["minimo"], p["cantidad"],
                        motivo[p["motivo"]], "YA PEDIDO" if p["estado"] == "pedido" else "pendiente"] for p in filas],
                      ["Código", "Producto", "Exist.", "Mín.", "Pedir", "Motivo", "Estado"])
        self.io.pausa()

    def editar_pedido(self) -> None:
        self._seguro(self._editar_pedido)

    def _editar_pedido(self) -> None:
        codigo = self._codigo()
        self.io.decir("  1. Cambiar cantidad a pedir\n  2. Marcar como ya pedido al proveedor\n"
                      "  3. Regresar a pendiente\n  4. Quitar de la lista")
        op = self.io.preguntar("Opción", obligatorio=True)
        if op == "1":
            self.inv.cambiar_cantidad_pedido(codigo, int(self.io.numero("Cantidad a pedir", minimo=1, entero=True)))
        elif op == "2":
            self.inv.marcar_pedido(codigo, True)
        elif op == "3":
            self.inv.marcar_pedido(codigo, False)
        elif op == "4":
            self.inv.quitar_pedido(codigo)
        else:
            self.io.decir("  Opción no válida.")
            return self.io.pausa()
        self.io.decir("  ✓ Listo.")
        self.io.pausa()

    def recibir(self) -> None:
        self._seguro(self._recibir)

    def _recibir(self) -> None:
        codigo = self._codigo()
        txt = self.io.preguntar("Piezas recibidas (Enter = la cantidad del pedido)")
        a = self.con_nota(lambda n: self.inv.recibir(codigo, int(txt) if txt else None, nota=n.get(codigo, "")))
        self.io.decir(f"  ✓ Existencia ahora: {self.inv.existencia(codigo)}")
        self.mostrar_alertas([a] if a else [], "AÚN POR DEBAJO DEL MÍNIMO")
        self.io.pausa()

    # ------------------------------------------------ pedidos realizados e ingreso
    def pedidos_realizados(self) -> None:
        self._seguro(self._pedidos_realizados)

    def _mostrar_ordenes(self, ordenes) -> None:
        self.m._tabla([[o["id"], o["fecha"][:10], o["proveedor"] or "-", o["lineas"], o["faltan_total"], o["etiqueta"]] for o in ordenes],
                      ["#", "Fecha", "Proveedor", "Prod.", "Faltan", "Estado"])

    def _pedidos_realizados(self) -> None:
        rec = self.app.recepciones
        self.io.titulo("PEDIDOS REALIZADOS A PROVEEDORES")
        ordenes = rec.ordenes()
        self._mostrar_ordenes(ordenes) if ordenes else self.io.decir("  (aún no hay pedidos)")
        self.io.decir("\n  1) Crear pedido con la lista de pedidos pendientes   2) Crear pedido tecleando renglones"
                      "\n  3) Ver el detalle y el log de uno   4) Cerrar con faltante   5) Cancelar   Enter = volver")
        op = self.io.preguntar("Opción")
        if op in ("1", "2"):
            prov = self.io.preguntar("Número de proveedor (Enter = sin proveedor)")
            nota = self.io.preguntar("Nota (opcional)")
            pid = int(prov) if prov else None
            if op == "1":
                oid = rec.orden_desde_lista(pid, nota=nota)
            else:
                lineas = []
                while True:
                    c = self.io.preguntar("Código (Enter para terminar)")
                    if not c:
                        break
                    lineas.append((c, int(self.io.numero("Cantidad pedida", 1, 1, entero=True))))
                oid = rec.crear_orden(lineas, pid, nota)
            self.io.decir(f"  ✓ Pedido #{oid} creado")
        elif op in ("3", "4", "5"):
            oid = int(self.io.numero("Número de pedido", None, 1, entero=True))
            if op == "3":
                o = rec.orden(oid)
                self.io.decir(f"\n  Pedido #{oid} · {o['proveedor'] or 'sin proveedor'} · {o['etiqueta']}")
                self.m._tabla([[r["codigo"], r["descripcion"][:30], r["pedida"], r["recibida"], r["faltan"], r["de_mas"]] for r in o["renglones"]],
                              ["Código", "Producto", "Pedidas", "Recibidas", "Faltan", "De más"])
                for x in reversed(rec.log(oid, 30)):
                    self.io.decir(f"   {x['fecha'][:16]}  {x['detalle']}")
            elif op == "4":
                rec.cerrar_orden(oid, self.io.preguntar("Motivo"))
                self.io.decir("  ✓ Pedido cerrado")
            else:
                rec.cancelar_orden(oid, self.io.preguntar("Motivo"))
                self.io.decir("  ✓ Pedido cancelado")
        self.io.pausa()

    def ingreso(self) -> None:
        self._seguro(self._ingreso)

    def _ingreso(self) -> None:
        rec = self.app.recepciones
        abiertos = rec.ordenes(solo_pendientes=True)
        self.io.titulo("INGRESO DE PEDIDOS")
        if abiertos:
            self._mostrar_ordenes(abiertos)
        txt = self.io.preguntar("Número de pedido que llegó (Enter = ingreso SIN pedido)")
        oid = int(txt) if txt else None
        lineas = []
        self.io.decir("  Escanea o teclea cada producto; cada lectura suma +1 (o escribe «código x cantidad»). Enter vacío = terminar.")
        while True:
            t = self.io.preguntar("Producto")
            if not t:
                break
            cant = 1
            if " x " in t.lower():
                t, _, n = t.lower().partition(" x ")
                cant = int(n)
            lineas.append((t.strip(), cant))
        if not lineas:
            return self.io.decir("  (nada que registrar)")
        r = self.con_nota(lambda n: rec.registrar_llegada(lineas, oid, notas_producto=n))
        self.io.decir(f"\n  ✓ Recepción #{r['recepcion_id']} guardada")
        self.m._tabla([[x["codigo"], x["descripcion"][:28], x["cantidad"], x["despues"],
                        "" if x["pedida"] is None else f"{x['pedida']}/{x['recibida']}",
                        "NO PEDIDO" if x["no_pedido"] else (f"+{x['de_mas']} de más" if x["de_mas"] else "")] for x in r["lineas"]],
                      ["Código", "Producto", "Llegó", "Existencia", "Ped./Rec.", "Nota"])
        for f in r["faltantes"]:
            self.io.decir(f"   ⚠ FALTÓ: {f['faltan']} × {f['descripcion']} ({f['codigo']}) — el pedido sigue abierto")
        if r["completa"]:
            self.io.decir("   ✓ Pedido completo")
        self.mostrar_alertas([], "")
        self.io.pausa()

    def recordatorios(self) -> None:
        self._seguro(self._recordatorios)

    def _recordatorios(self) -> None:
        self.io.titulo("RECORDAR AL PROVEEDOR: MATERIAL QUE FALTÓ")
        recs = self.app.recepciones.recordatorios()
        if not recs:
            self.io.decir("  Nada pendiente con los proveedores.")
        for r in recs:
            self.io.decir(f"\n  Pedido #{r['orden_id']} · {r['proveedor']} · tel. {r['telefono'] or '-'} · desde {r['desde'][:10]}")
            self.io.decir("\n".join("    " + ln for ln in r["texto"].splitlines()))
        self.io.pausa()

    def exportar_pedidos(self) -> None:
        ruta = self.app.rutas.salidas / "pedidos.csv"
        n = self.inv.exportar_pedidos_csv(ruta)
        self.io.decir(f"  ✓ {n} productos exportados a {ruta}")
        self.io.pausa()

    def historial(self) -> None:
        self._seguro(self._historial)

    def _historial(self) -> None:
        codigo = self._codigo()
        filas = self.inv.movimientos(codigo, 30)
        if not filas:
            self.io.decir("  Sin movimientos.")
            return self.io.pausa()
        self.m._tabla([[f["fecha"], f["delta"], f["resultante"], f["motivo"], f["referencia"]] for f in filas],
                      ["Fecha", "Cambio", "Quedó", "Motivo", "Referencia"])
        self.io.pausa()

    # ---------------------------------------------------------------- ventas
    def menu_ventas(self) -> None:
        self.io.menu("VENTAS Y FACTURAS", [
            ("Nueva venta", self.nueva_venta),
            ("Ver ventas", self.ver_ventas),
            ("Nota de venta en PDF (hoja carta) de una venta", self.factura),
            ("Cancelar una venta", self.cancelar),
            ("Resumen de ventas", self.resumen),
            ("Datos del negocio, IVA y ancho de ticket (solo root)", self.datos_negocio),
            ("Ticket (58 u 80 mm) de una venta", self.ticket),
            ("Exportar para facturar (facturas y público general)", self.m.datos.menu_facturar),
            ("Logo del negocio (solo root)", self.logo_negocio),
        ])

    def nueva_venta(self) -> None:
        self._seguro(self._nueva_venta)

    def _nueva_venta(self) -> None:
        self.io.titulo("NUEVA VENTA")
        cot = self.ven.nueva()
        self.io.decir("  Escribe códigos de 4 caracteres. Enter vacío para terminar.")
        while True:
            codigo = self.io.preguntar("Código").upper()
            if not codigo:
                break
            try:
                cant = int(self.io.numero("Cantidad", 1, 1, entero=True))
                it = cot.agregar(codigo, cant)
                hay = self.inv.existencia(codigo)
                extra = f"   (existencia: {hay})" if hay is not None else ""
                aviso = "   ⚠ SIN PRECIO" if it["precio_unitario"] <= 0 else ""
                self.io.decir(f"   + {it['clave_mostrar']}  x{cant}  ${it['precio_unitario']:.2f} = ${it['subtotal']:.2f}{extra}{aviso}")
            except ValueError as e:
                self.io.decir(f"   ✗ {e}")
        if not cot.items:
            self.io.decir("  Venta vacía: no se guardó nada.")
            return self.io.pausa()
        self.io.decir(f"\n  {len(cot.items)} renglón(es)   TOTAL: ${cot.total:,.2f}")
        if not self.io.confirmar("¿Confirmar la venta?", True):
            self.io.decir("  Venta descartada.")
            return self.io.pausa()
        factura, cliente_id = self.io.confirmar("¿El cliente pide factura?", False), None
        if factura:
            cliente_id = self.m.datos.elegir_cliente(exigir_fiscales=True)
            if cliente_id is None:
                self.io.decir("  Sin cliente no se puede facturar: venta cancelada (nada se guardó).")
                return self.io.pausa()
        cliente = self.io.preguntar("Nombre del cliente (opcional)") if not factura else ""
        pago = self.io.preguntar(f"Forma de pago ({'/'.join(FORMAS_PAGO)})", "efectivo")
        calc = self.ven.calcular(cot, pago)
        if calc["descuento"] > 0:
            self.io.decir(f"  Pago en efectivo: descuento {calc['tasa'] * 100:g}%  -${calc['descuento']:,.2f}"
                          f"  →  TOTAL A COBRAR ${calc['total']:,.2f}")
        args = dict(cliente=cliente, pago=pago, factura=factura, cliente_id=cliente_id)
        try:
            venta = self.ven.confirmar(cot, **args)
        except ErrorVenta as e:
            self.io.decir(f"\n   ✗ {e}")
            if "No alcanza" in str(e) and self.io.confirmar("¿Vender de todos modos (el inventario quedará en negativo)?", False):
                venta = self.ven.confirmar(cot, permitir_sin_existencia=True, **args)
            else:
                return self.io.pausa()
        self.io.decir(f"\n  ✓ Venta {venta.folio_texto} guardada como "
                      f"{'FACTURA' if venta.tipo == 'factura' else 'PÚBLICO GENERAL'}. Total ${venta.total:,.2f}")
        for adv in venta.advertencias:
            self.io.decir(f"  ⚠ {adv}")
        self.mostrar_alertas(venta.alertas)
        ancho = self.ven.datos_negocio()["ticket_ancho"]
        if self.io.confirmar(f"¿Generar el ticket de {ancho} mm?", True):
            self.io.decir(f"  ✓ Ticket: {self.ven.ticket(venta.folio)}")
        if self.io.confirmar("¿Nota de venta en PDF hoja carta?", False):
            self.io.decir(f"  ✓ PDF: {self.ven.nota_pdf(venta.folio)}")
        self.io.pausa()

    def ver_ventas(self) -> None:
        hoy = self.io.confirmar("¿Solo las de hoy?", True)
        t = self.io.preguntar("Tipo: [P]úblico general, [F]acturas o Enter = todas").lower()[:1]
        ventas = self.ven.listar(desde=date.today() if hoy else None, limite=100,
                                 tipo={"p": "publico", "f": "factura"}.get(t))
        self.io.titulo("VENTAS")
        if not ventas:
            self.io.decir("  Sin ventas.")
            return self.io.pausa()
        self.m._tabla([[v.folio_texto, v.fecha, "FACTURA" if v.tipo == "factura" else "Púb. gral.", v.cliente[:18],
                        v.pago, f"${v.total:,.2f}", "" if v.activa else "CANCELADA"] for v in ventas],
                      ["Folio", "Fecha", "Tipo", "Cliente", "Pago", "Total", ""])
        self.io.pausa()

    def factura(self) -> None:
        self._seguro(self._factura)

    def _factura(self) -> None:
        folio = int(self.io.numero("Folio de la venta", minimo=1, entero=True))
        self.io.decir(f"  ✓ PDF: {self.ven.nota_pdf(folio)}")
        self.io.pausa()

    def ticket(self) -> None:
        self._seguro(self._ticket)

    def _ticket(self) -> None:
        folio = int(self.io.numero("Folio de la venta", minimo=1, entero=True))
        ancho = int(self.io.numero("Ancho del papel en mm (58 u 80)", self.ven.datos_negocio()["ticket_ancho"], 58, entero=True))
        formato = self.io.preguntar("Formato: pdf o txt (texto plano)", "pdf").lower()
        self.io.decir(f"  ✓ Ticket: {self.ven.ticket(folio, ancho, formato)}")
        self.io.pausa()

    def cancelar(self) -> None:
        self._seguro(self._cancelar)

    def _cancelar(self) -> None:
        folio = int(self.io.numero("Folio de la venta a cancelar", minimo=1, entero=True))
        v = self.ven.obtener(folio)
        self.io.decir(f"  Venta {v.folio_texto} del {v.fecha} por ${v.total:,.2f} ({len(v.items)} renglones)")
        if not self.io.confirmar("¿Cancelar y regresar las piezas al inventario?", False):
            return self.io.pausa()
        motivo = self.io.preguntar("Motivo (opcional)")
        try:
            self.ven.cancelar(folio, motivo)
        except ErrorVenta as e:
            if "ya se exportó" not in str(e):
                raise
            self.io.decir(f"\n   ⚠ {e}")
            if not self.io.confirmar("¿Cancelarla de todos modos (ya la revisaste con tu contador)?", False):
                return self.io.pausa()
            self.ven.cancelar(folio, motivo, forzar=True)
        self.io.decir("  ✓ Venta cancelada.")
        self.io.pausa()

    def resumen(self) -> None:
        hoy = self.io.confirmar("¿Solo hoy?", True)
        r = self.ven.resumen(desde=date.today() if hoy else None)
        self.io.titulo("RESUMEN DE VENTAS" + (" (HOY)" if hoy else ""))
        self.io.decir(f"  Ventas: {r['ventas']}   Canceladas: {r['canceladas']}")
        self.io.decir(f"  Total vendido: ${r['total']:,.2f}   Ticket promedio: ${r['ticket_promedio']:,.2f}")
        for pago, t in r["por_pago"].items():
            self.io.decir(f"    {pago}: ${t:,.2f}")
        if r["mas_vendidos"]:
            self.io.decir("\n  Más vendidos:")
            self.m._tabla([[p["codigo"], p["descripcion"][:34], p["piezas"], f"${p['importe']:,.2f}"]
                           for p in r["mas_vendidos"]], ["Código", "Producto", "Piezas", "Importe"])
        self.io.pausa()

    def datos_negocio(self) -> None:
        self._seguro(self._datos_negocio)

    def logo_negocio(self) -> None:
        self._seguro(self._logo_negocio)

    def _logo_negocio(self) -> None:
        marca = self.m.app.marca
        self.io.decir(f"  Logo actual: {'sí' if marca.ruta_logo() else 'no hay'}. Se imprime arriba del ticket en PDF y de la nota carta.")
        ruta = self.io.preguntar("Ruta de la imagen nueva (Enter = sin cambios; «quitar» = borrar el logo)", "").strip().strip('"')
        if ruta.lower() == "quitar":
            self.m.app.exigir("cambiar el logo del negocio", solo_root=True)
            self.io.decir("  ✓ Logo quitado." if marca.quitar_logo() else "  (no había logo propio)")
        elif ruta:
            with open(ruta, "rb") as f:
                marca.guardar_logo(f.read())
            self.io.decir("  ✓ Logo guardado.")
        self.io.pausa()

    def _datos_negocio(self) -> None:
        d = self.ven.datos_negocio()
        self.io.decir("  Enter conserva el valor actual. La factura es un comprobante interno, no un CFDI.")
        self.ven.guardar_datos_negocio(
            nombre=self.io.preguntar("Nombre del negocio", d["nombre"]),
            direccion=self.io.preguntar("Dirección", d["direccion"]),
            telefono=self.io.preguntar("Teléfono", d["telefono"]),
            rfc=self.io.preguntar("RFC", d["rfc"]),
            cp=self.io.preguntar("Código postal del negocio", d["cp"]),
            ticket_ancho=int(self.io.numero("Ancho de ticket por defecto en mm (58 u 80)", d["ticket_ancho"], 58, entero=True)),
            nombre_programa=self.io.preguntar("Nombre del programa", d["nombre_programa"]),
            iva_tasa=self.io.numero("Tasa de IVA incluida en los precios (0 = no desglosar, 0.16 = 16 %)", d["iva_tasa"], 0),
            descuento_efectivo=self.io.numero("Descuento por pago en efectivo (0 = ninguno, 0.08 = 8 %)", d["descuento_efectivo"], 0))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    # -------------------------------------------------------------- utilidades
    def _seguro(self, fn) -> None:
        try:
            fn()
        except (ErrorInventario, ErrorVenta, ValueError) as e:
            self.io.decir(f"\n   ✗ {e}")
            self.io.pausa()
