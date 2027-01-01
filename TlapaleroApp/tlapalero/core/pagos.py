"""Pagos pendientes: lo que los clientes le deben al negocio y lo que el negocio le debe a sus proveedores.

* Clientes: ventas con pago diferido (a cuenta, contra entrega, paga después). Los abonos se registran con
  ``ventas.registrar_pago``; aquí solo se consultan y se resumen.
* Proveedores: cada PEDIDO (recepción de mercancía) puede llevar un costo y pagos: pagado todo, anticipo/parcial o pendiente con fecha
  aproximada de pago. Cada registro muestra lo recibido y lo que falta, lo pagado y todas las fechas.
* Los pagos nunca se borran: se anulan y queda el rastro.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from .ventas import ErrorVenta, FORMAS_PAGO


class ErrorPago(ValueError):
    pass


class ServicioPagos:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    # ------------------------------------------------------------------ clientes
    def deudas_clientes(self, cliente_id: Optional[int] = None) -> dict:
        filas = self.app.ventas.pendientes_de_cobro(cliente_id)
        return {"total": round(sum(f["saldo"] for f in filas), 2), "vencido": round(sum(f["saldo"] for f in filas if f["vencido"]), 2),
                "registros": filas}

    # --------------------------------------------------------------- proveedores
    def _estado(self, costo: Optional[float], pagado: float) -> str:
        if costo is None:
            return "sin_costo" if pagado <= 0 else "parcial"
        if pagado >= costo - 0.004:
            return "pagado"
        return "parcial" if pagado > 0 else "pendiente"

    def _ficha_orden(self, oid: int) -> dict:
        o = self.app.recepciones.orden(oid)
        pagos = self.app.ventas.pagos_de("orden", oid)
        pagado = round(sum(p["monto"] for p in pagos), 2)
        costo = o.get("costo_total")
        recs = [dict(f) for f in self.db.consultar("SELECT fecha, usuario, nota FROM recepciones WHERE orden_id=? ORDER BY id", (oid,))]
        hoy = date.today().isoformat()
        aprox = o.get("fecha_pago_aprox")
        estado = self._estado(costo, pagado)
        return {"orden_id": oid, "fecha_pedido": o["fecha"], "proveedor_id": o["proveedor_id"], "proveedor": o["proveedor"],
                "estado_pedido": o["estado"], "etiqueta_pedido": o["etiqueta"],
                "recibido": sum(r["recibida"] for r in o["renglones"]), "pedido": sum(r["pedida"] for r in o["renglones"]),
                "faltan": o["faltan_total"], "de_mas": o["de_mas_total"],
                "renglones": [{"codigo": r["codigo"], "pedida": r["pedida"], "recibida": r["recibida"], "faltan": r["faltan"]} for r in o["renglones"]],
                "costo_total": costo, "pagado": pagado, "saldo": None if costo is None else max(0.0, round(costo - pagado, 2)),
                "estado_pago": estado, "fecha_pago_aprox": aprox, "vencido": bool(aprox and aprox < hoy and estado not in ("pagado",)),
                "fechas_recepcion": [r["fecha"] for r in recs], "pagos": [{"id": p["id"], "fecha": p["fecha"], "monto": p["monto"],
                                                                         "metodo": p["metodo"], "nota": p["nota"]} for p in pagos]}

    def deudas_proveedores(self, proveedor_id: Optional[int] = None, solo_pendientes: bool = True) -> dict:
        regs = []
        for f in self.db.consultar("SELECT id FROM ordenes_compra WHERE estado<>'cancelada' ORDER BY id DESC"):
            r = self._ficha_orden(f["id"])
            if proveedor_id is not None and r["proveedor_id"] != proveedor_id:
                continue
            if solo_pendientes and r["estado_pago"] in ("pagado",):
                continue
            regs.append(r)
        return {"total": round(sum(r["saldo"] or 0 for r in regs), 2), "sin_costo": sum(1 for r in regs if r["costo_total"] is None),
                "registros": regs}

    def ficha_orden(self, orden_id: int) -> dict:
        return self._ficha_orden(orden_id)

    def fijar_costo(self, orden_id: int, costo_total: Optional[float], fecha_pago_aprox=None) -> dict:
        """Costo total del pedido y, si queda pendiente, la fecha aproximada en que se pagará."""
        self.app.recepciones.orden(orden_id)
        if costo_total is not None and float(costo_total) < 0:
            raise ErrorPago("El costo no puede ser negativo")
        aprox = self.app.ventas._fecha_promesa(fecha_pago_aprox) if fecha_pago_aprox not in (None, "") else None
        self.db.ejecutar("UPDATE ordenes_compra SET costo_total=?, fecha_pago_aprox=? WHERE id=?",
                         (None if costo_total is None else round(float(costo_total), 2), aprox, orden_id))
        return self._ficha_orden(orden_id)

    def pagar_orden(self, orden_id: int, monto: float, metodo: str = "transferencia", nota: str = "") -> dict:
        f = self._ficha_orden(orden_id)
        monto = round(float(monto), 2)
        if monto <= 0:
            raise ErrorPago("El monto del pago debe ser mayor a 0")
        if f["costo_total"] is None:
            raise ErrorPago("Primero anota el costo del pedido")
        if monto > f["saldo"] + 0.004:
            raise ErrorPago(f"El pago (${monto:,.2f}) es mayor que lo pendiente (${f['saldo']:,.2f})")
        metodo = (metodo or "transferencia").strip().lower()
        if metodo not in FORMAS_PAGO:
            raise ErrorPago(f"Forma de pago desconocida: {metodo} (usa {', '.join(FORMAS_PAGO)})")
        with self.db.transaccion():
            self.app.ventas._insertar_pago("orden", orden_id, monto, metodo, nota)
        return self._ficha_orden(orden_id)

    def anular_pago_orden(self, pago_id: int, motivo: str = "") -> dict:
        f = self.db.uno("SELECT * FROM pagos WHERE id=? AND tipo='orden'", (pago_id,))
        if f is None or f["anulado"]:
            raise ErrorPago(f"No existe el pago {pago_id} (o ya estaba anulado)")
        self.db.ejecutar("UPDATE pagos SET anulado=1, nota=nota||? WHERE id=?", (f" [anulado: {motivo.strip()}]", pago_id))
        return self._ficha_orden(f["ref"])

    # ------------------------------------------------------------------- resumen
    def resumen(self) -> dict:
        c, p = self.deudas_clientes(), self.deudas_proveedores()
        return {"clientes_total": c["total"], "clientes_vencido": c["vencido"], "clientes_registros": len(c["registros"]),
                "proveedores_total": p["total"], "proveedores_registros": len(p["registros"]), "proveedores_sin_costo": p["sin_costo"]}
