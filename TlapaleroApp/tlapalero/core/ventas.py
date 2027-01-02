"""Ventas: confirmar una venta, descontar existencias, cancelar y resumir.

Una venta se arma con la misma ``Cotizacion`` que ya usa la app (``app.nueva_cotizacion()``), así
que "cotizar" y "vender" comparten búsqueda de códigos, precios y cantidades.

Confirmar es atómico: folio, renglones y descuento de existencias se guardan en una sola transacción.
Si algo falla (por ejemplo, no alcanza una existencia), no queda nada a medias.
Los precios y nombres se **congelan** en la venta: cambiar un precio después no altera ventas pasadas.
"""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from .inventario import Alerta, ErrorInventario
from ..storage.negocio_store import ahora

FORMAS_PAGO = ("efectivo", "tarjeta", "tarjeta_debito", "transferencia", "otro")
ETIQUETAS_PAGO = {"efectivo": "Efectivo", "tarjeta": "Tarjeta de crédito", "tarjeta_debito": "Tarjeta de débito",
                  "transferencia": "Transferencia", "otro": "Otro"}


class ErrorVenta(ValueError):
    pass


class ErrorCreditoRevision(ErrorVenta):
    """El cliente tiene el crédito «a revisión» y la venta deja un pago pendiente: hay que confirmar antes de seguir."""


ESTADOS_PAGO = {"pagado": "Pagado", "a_cuenta": "A cuenta (anticipo)", "contra_entrega": "Contra entrega",
                "pago_posterior": "Paga después (cliente especial)"}
ENTREGAS = {"mostrador": "En mostrador", "domicilio": "Envío a domicilio"}


@dataclass
class Venta:
    folio: int
    fecha: str
    total: float
    cliente: str
    pago: str
    nota: str
    estado: str
    items: list[dict] = field(default_factory=list)
    alertas: list[Alerta] = field(default_factory=list)     # solo al confirmar
    descuento: float = 0.0                                  # descuento por pago en efectivo (ya restado de ``total``)
    tipo: str = "publico"                                   # 'publico' (público general) | 'factura'
    cliente_id: Optional[int] = None
    cliente_fiscal: Optional[dict] = None                   # datos del cliente congelados al vender
    corte_id: Optional[int] = None
    exportada_en: Optional[str] = None
    advertencias: list[str] = field(default_factory=list)   # solo al confirmar
    entrega: str = "mostrador"                              # 'mostrador' | 'domicilio'
    direccion_entrega: Optional[dict] = None                # dirección congelada al vender (solo domicilio)
    estado_pago: str = "pagado"                             # ver ESTADOS_PAGO
    fecha_promesa: Optional[str] = None                     # fecha prometida de pago (aproximada)
    subrogado: str = ""                                     # a quién se le vendió en nombre del cliente
    exportaciones: int = 0                                  # cuántas veces se exportó para facturar
    pagos: list[dict] = field(default_factory=list)         # anticipos/abonos (no anulados)
    pagado: float = 0.0
    saldo: float = 0.0
    atendio: str = ""                                       # usuario que hizo la venta («Le atendió …»); vacío en ventas anteriores

    @property
    def activa(self) -> bool:
        return self.estado == "activa"

    @property
    def folio_texto(self) -> str:
        return f"{self.folio:06d}"

    @property
    def bruto(self) -> float:
        """Importe antes del descuento (con IVA incluido)."""
        return round(self.total + self.descuento, 2)

    @property
    def pendiente_de_pago(self) -> bool:
        return self.activa and self.saldo > 0.004

    @property
    def exportada(self) -> bool:
        return bool(self.exportada_en or self.corte_id)


def _rango(desde: Optional[date | str], hasta: Optional[date | str]) -> tuple[str, str]:
    def a_texto(v, fin: bool) -> str:
        if v is None:
            return "9999-12-31 23:59:59" if fin else "0000-01-01 00:00:00"
        if isinstance(v, datetime):
            return v.strftime("%Y-%m-%d %H:%M:%S")
        s = v.isoformat() if isinstance(v, date) else str(v)
        if len(s) == 10:                      # solo fecha: cubre el día completo
            return s + (" 23:59:59" if fin else " 00:00:00")
        return s
    return a_texto(desde, False), a_texto(hasta, True)


class ServicioVentas:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio
        self.inv = app.inventario

    # ---------------------------------------------------------------- descuento
    def tasa_descuento(self, pago: str) -> float:
        """Las ventas en efectivo llevan el descuento configurado (por defecto 8 %); las demás formas de pago, no."""
        return self.datos_negocio()["descuento_efectivo"] if (pago or "").strip().lower() == "efectivo" else 0.0

    def calcular(self, cot, pago: str = "efectivo") -> dict:
        """Importes de una venta en preparación: bruto, descuento por renglón (redondeado a centavos) y total."""
        tasa = self.tasa_descuento(pago)
        bruto = round(sum(i["cantidad"] * i["precio_unitario"] for i in cot.items), 2)
        descuento = round(sum(round(i["cantidad"] * i["precio_unitario"] * tasa, 2) for i in cot.items), 2)
        return {"bruto": bruto, "descuento": descuento, "total": round(bruto - descuento, 2), "tasa": tasa}

    # ------------------------------------------------------------------ armado
    def nueva(self):
        """Venta en preparación (una ``Cotizacion``)."""
        return self.app.nueva_cotizacion()

    # --------------------------------------------------------------- confirmar
    def confirmar(self, cot, cliente: str = "", pago: str = "efectivo", nota: str = "",
                  permitir_sin_existencia: bool = False, factura: bool = False,
                  cliente_id: Optional[int] = None, entrega: str = "mostrador", direccion_id: Optional[int] = None,
                  estado_pago: str = "pagado", anticipo: float = 0.0, metodo_anticipo: str = "",
                  fecha_promesa: Optional[str] = None, subrogado_id: Optional[int] = None,
                  confirmar_credito: bool = False) -> Venta:
        """``factura=True`` registra la venta como «Factura» (el cliente la pidió); exige un cliente de la
        cartera con RFC, razón social y código postal fiscal. Sin factura es «Público general»."""
        if not cot.items:
            raise ErrorVenta("La venta está vacía")
        cliente_fiscal, advertencias = None, []
        if cliente_id is not None:
            try:
                cliente_fiscal = self.app.clientes.obtener(cliente_id)
            except ValueError as e:
                raise ErrorVenta(str(e))
            if not cliente_fiscal["activo"]:
                raise ErrorVenta(f"El cliente {cliente_fiscal['nombre']} está desactivado")
            cliente = cliente or cliente_fiscal["nombre"]
        if factura:
            if cliente_fiscal is None:
                raise ErrorVenta("Para una venta con factura elige un cliente de la cartera")
            falta, recomendados = self.app.clientes.faltantes_factura(cliente_fiscal)
            if falta:
                raise ErrorVenta(f"A {cliente_fiscal['nombre']} le faltan datos fiscales para facturar: "
                                 + ", ".join(falta) + ". Complétalos en Clientes.")
            if recomendados:
                advertencias.append("Faltan datos recomendados para el CFDI: " + ", ".join(recomendados))
        entrega = (entrega or "mostrador").strip().lower()
        estado_pago = (estado_pago or "pagado").strip().lower()
        if entrega not in ENTREGAS:
            raise ErrorVenta(f"Tipo de entrega desconocido: {entrega} (usa {', '.join(ENTREGAS)})")
        if estado_pago not in ESTADOS_PAGO:
            raise ErrorVenta(f"Estado de pago desconocido: {estado_pago} (usa {', '.join(ESTADOS_PAGO)})")
        direccion_json, nombre_subrogado = None, ""
        if entrega == "domicilio":
            if cliente_fiscal is None:
                raise ErrorVenta("Para un envío a domicilio elige un cliente (si no existe, créalo en ese momento)")
            if direccion_id is None:
                raise ErrorVenta("Elige la dirección de entrega del cliente (o agrégala)")
            try:
                dire = self.app.clientes.direccion(direccion_id)
            except ValueError as e:
                raise ErrorVenta(str(e))
            if dire["cliente_id"] != cliente_id or not dire["activo"]:
                raise ErrorVenta("Esa dirección no es una dirección activa de este cliente")
            direccion_json = json.dumps(dire, ensure_ascii=False)
        if subrogado_id is not None:
            if cliente_fiscal is None:
                raise ErrorVenta("Un subrogado necesita un cliente")
            try:
                sub = self.app.clientes.subrogado(subrogado_id)
            except ValueError as e:
                raise ErrorVenta(str(e))
            if sub["cliente_id"] != cliente_id or not sub["activo"]:
                raise ErrorVenta("Ese subrogado no pertenece a este cliente")
            nombre_subrogado = sub["nombre"]
        tipo = "factura" if factura else "publico"
        pago = (pago or "efectivo").strip().lower()
        if pago not in FORMAS_PAGO:
            raise ErrorVenta(f"Forma de pago desconocida: {pago} (usa {', '.join(FORMAS_PAGO)})")
        sin_precio = sorted({i["codigo"] for i in cot.items if i["precio_unitario"] <= 0})
        if sin_precio:
            raise ErrorVenta("No se puede vender sin precio: " + ", ".join(sin_precio)
                             + ". Captura el precio en la pestaña Precios.")

        # existencias necesarias por código (un mismo código puede estar en varios renglones)
        necesarias: dict[str, int] = defaultdict(int)
        for i in cot.items:
            necesarias[i["codigo"]] += i["cantidad"]
        if not permitir_sin_existencia:
            faltan = []
            for codigo, n in necesarias.items():
                hay = self.inv.existencia(codigo)
                if hay is not None and hay < n:
                    faltan.append(f"{codigo} ({self.inv.descripcion(codigo)}): hay {hay}, se piden {n}")
            if faltan:
                raise ErrorVenta("No alcanza la existencia de:\n  " + "\n  ".join(faltan))

        tasa_desc = self.tasa_descuento(pago)
        desc_item = [round(i["cantidad"] * i["precio_unitario"] * tasa_desc, 2) for i in cot.items]
        descuento = round(sum(desc_item), 2)
        total = round(sum(i["cantidad"] * i["precio_unitario"] for i in cot.items) - descuento, 2)
        anticipo = round(float(anticipo or 0), 2)
        promesa = self._fecha_promesa(fecha_promesa)
        if estado_pago == "pagado":
            anticipo, promesa = 0.0, None
        else:
            if anticipo < 0 or anticipo >= total:
                raise ErrorVenta("El anticipo debe ser mayor o igual a 0 y menor al total de la venta")
            if estado_pago == "a_cuenta" and anticipo <= 0:
                raise ErrorVenta("Una venta «a cuenta» necesita un anticipo mayor a 0")
            if estado_pago == "contra_entrega" and entrega != "domicilio":
                raise ErrorVenta("«Contra entrega» solo aplica a envíos a domicilio")
            if estado_pago in ("a_cuenta", "pago_posterior") and promesa is None:
                raise ErrorVenta("Escribe la fecha aproximada en que se pagará el resto (AAAA-MM-DD)")
            if estado_pago in ("a_cuenta", "pago_posterior") and cliente_fiscal is None:
                raise ErrorVenta("Un pago diferido necesita un cliente de la cartera")
            credito = (cliente_fiscal or {}).get("credito", "no_habilitado")
            if estado_pago in ("a_cuenta", "pago_posterior") and credito == "no_habilitado":
                raise ErrorVenta(f"{cliente_fiscal['nombre']} no tiene el crédito habilitado: no se le puede dejar un pago pendiente. "
                                 "Cámbialo en la cartera de clientes o cobra el total.")
            if credito == "a_revision":
                if not confirmar_credito:
                    raise ErrorCreditoRevision(f"CRÉDITO A REVISIÓN: el crédito de {cliente_fiscal['nombre']} está a revisión y esta venta "
                                               f"deja ${total - anticipo:,.2f} pendiente de pago.")
                advertencias.append(f"Crédito a revisión: quedan ${total - anticipo:,.2f} pendientes de {cliente_fiscal['nombre']}.")
        alertas: dict[str, Alerta] = {}
        with self.db.transaccion():
            cur = self.db.ejecutar(
                "INSERT INTO ventas(fecha, total, descuento, cliente, pago, nota, tipo, cliente_id, cliente_json, entrega, direccion_json, "
                "estado_pago, fecha_promesa, subrogado, atendio) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ahora(), total, descuento, cliente.strip(), pago, nota.strip(), tipo, cliente_id,
                 json.dumps(cliente_fiscal, ensure_ascii=False) if cliente_fiscal else None,
                 entrega, direccion_json, estado_pago, promesa, nombre_subrogado, self._usuario()))
            folio = cur.lastrowid
            if anticipo > 0:
                self._insertar_pago("venta", folio, anticipo, (metodo_anticipo or pago), "anticipo")
            for i, d in zip(cot.items, desc_item):
                self.db.ejecutar(
                    "INSERT INTO venta_items(folio, codigo, descripcion, cantidad, precio, subtotal, descuento) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (folio, i["codigo"], i["clave_mostrar"], i["cantidad"], i["precio_unitario"],
                     round(i["cantidad"] * i["precio_unitario"], 2), d))
            for codigo, n in necesarias.items():
                if self.inv.controlado(codigo):
                    try:
                        a = self.inv._aplicar(codigo, -n, "venta", f"venta {folio:06d}",
                                              permitir_negativo=permitir_sin_existencia)
                    except ErrorInventario as e:        # defensa extra: se revierte toda la venta
                        raise ErrorVenta(str(e))
                    if a is not None:
                        alertas[codigo] = a
        venta = self.obtener(folio)
        venta.alertas = sorted(alertas.values(), key=lambda a: (a.nivel != "agotado", a.codigo))
        venta.advertencias = advertencias
        return venta

    # ---------------------------------------------------------------- consulta
    def obtener(self, folio: int) -> Venta:
        v = self.db.uno("SELECT * FROM ventas WHERE folio=?", (folio,))
        if v is None:
            raise ErrorVenta(f"No existe la venta {folio}")
        items = [dict(f) for f in self.db.consultar(
            "SELECT codigo, descripcion, cantidad, precio, subtotal, descuento FROM venta_items WHERE folio=? ORDER BY id",
            (folio,))]
        pagos = self.pagos_de("venta", folio)
        pagado = round(sum(p["monto"] for p in pagos), 2)
        saldo = 0.0 if v["estado_pago"] == "pagado" else max(0.0, round(v["total"] - pagado, 2))
        return Venta(v["folio"], v["fecha"], v["total"], v["cliente"], v["pago"], v["nota"], v["estado"], items,
                     descuento=v["descuento"], tipo=v["tipo"], cliente_id=v["cliente_id"],
                     cliente_fiscal=json.loads(v["cliente_json"]) if v["cliente_json"] else None,
                     corte_id=v["corte_id"], exportada_en=v["exportada_en"], entrega=v["entrega"],
                     direccion_entrega=json.loads(v["direccion_json"]) if v["direccion_json"] else None,
                     estado_pago=v["estado_pago"], fecha_promesa=v["fecha_promesa"], subrogado=v["subrogado"],
                     exportaciones=v["exportaciones"], atendio=v["atendio"] or "", pagos=pagos, pagado=v["total"] if v["estado_pago"] == "pagado" else pagado, saldo=saldo)

    def listar(self, desde=None, hasta=None, incluir_canceladas: bool = True, limite: int = 500,
               tipo: Optional[str] = None) -> list[Venta]:
        """``tipo``: ``'publico'`` (público general), ``'factura'`` o ``None`` (todas)."""
        a, b = _rango(desde, hasta)
        sql, params = "SELECT folio FROM ventas WHERE fecha BETWEEN ? AND ?", [a, b]
        if not incluir_canceladas:
            sql += " AND estado='activa'"
        if tipo:
            sql += " AND tipo=?"
            params.append(tipo)
        sql += " ORDER BY folio DESC LIMIT ?"
        return [self.obtener(f["folio"]) for f in self.db.consultar(sql, params + [limite])]

    # ------------------------------------------------------------------- pagos
    @staticmethod
    def _fecha_promesa(valor) -> Optional[str]:
        if valor in (None, ""):
            return None
        t = valor.isoformat() if isinstance(valor, (date, datetime)) else str(valor).strip()
        try:
            datetime.strptime(t[:10], "%Y-%m-%d")
        except ValueError:
            raise ErrorVenta(f"Fecha no válida: {t} (usa AAAA-MM-DD)") from None
        return t[:10]

    def _usuario(self) -> str:
        s = getattr(self.app, "sesion", None)
        return getattr(s, "usuario", "") or ""

    def _insertar_pago(self, tipo: str, ref: int, monto: float, metodo: str, nota: str = "") -> int:
        return self.db.ejecutar("INSERT INTO pagos(tipo, ref, monto, fecha, metodo, nota, usuario) VALUES(?,?,?,?,?,?,?)",
                                (tipo, ref, round(monto, 2), ahora(), (metodo or "").strip(), (nota or "").strip(), self._usuario())).lastrowid

    def pagos_de(self, tipo: str, ref: int) -> list[dict]:
        return [dict(f) for f in self.db.consultar("SELECT * FROM pagos WHERE tipo=? AND ref=? AND anulado=0 ORDER BY id", (tipo, ref))]

    def registrar_pago(self, folio: int, monto: float, metodo: str = "efectivo", nota: str = "") -> Venta:
        """Abono o liquidación de una venta con pago pendiente. Al llegar el saldo a 0 la venta queda «pagada»."""
        v = self.obtener(folio)
        if not v.activa:
            raise ErrorVenta(f"La venta {v.folio_texto} está cancelada")
        if v.saldo <= 0.004:
            raise ErrorVenta(f"La venta {v.folio_texto} no tiene saldo pendiente")
        monto = round(float(monto), 2)
        if monto <= 0:
            raise ErrorVenta("El monto del pago debe ser mayor a 0")
        if monto > v.saldo + 0.004:
            raise ErrorVenta(f"El pago (${monto:,.2f}) es mayor que el saldo (${v.saldo:,.2f})")
        metodo = (metodo or "efectivo").strip().lower()
        if metodo not in FORMAS_PAGO:
            raise ErrorVenta(f"Forma de pago desconocida: {metodo} (usa {', '.join(FORMAS_PAGO)})")
        with self.db.transaccion():
            self._insertar_pago("venta", folio, monto, metodo, nota)
            if round(v.saldo - monto, 2) <= 0.004:
                self.db.ejecutar("UPDATE ventas SET estado_pago='pagado', fecha_promesa=NULL WHERE folio=?", (folio,))
        return self.obtener(folio)

    def anular_pago(self, pago_id: int, motivo: str = "") -> Venta:
        """Anula un pago registrado por error (no se borra: queda marcado). La venta vuelve a tener saldo."""
        f = self.db.uno("SELECT * FROM pagos WHERE id=? AND tipo='venta'", (pago_id,))
        if f is None or f["anulado"]:
            raise ErrorVenta(f"No existe el pago {pago_id} (o ya estaba anulado)")
        v = self.obtener(f["ref"])
        with self.db.transaccion():
            self.db.ejecutar("UPDATE pagos SET anulado=1, nota=nota||? WHERE id=?", (f" [anulado: {motivo.strip()}]", pago_id))
            restante = round(sum(p["monto"] for p in self.pagos_de("venta", v.folio)), 2)
            if v.estado_pago == "pagado" and restante < v.total - 0.004:
                # una venta que ya estaba «pagada» vuelve a quedar «a cuenta» con lo que reste pagado
                self.db.ejecutar("UPDATE ventas SET estado_pago='a_cuenta' WHERE folio=?", (v.folio,))
        return self.obtener(f["ref"])

    def actualizar_pendiente(self, folio: int, fecha_promesa=None, estado_pago: Optional[str] = None) -> Venta:
        """Corrige los datos de una venta con pago pendiente (fecha prometida, o pasar entre a cuenta / contra entrega / paga después)."""
        v = self.obtener(folio)
        if not v.pendiente_de_pago:
            raise ErrorVenta(f"La venta {v.folio_texto} no tiene pago pendiente")
        sets, params = [], []
        if fecha_promesa is not None:
            sets.append("fecha_promesa=?")
            params.append(self._fecha_promesa(fecha_promesa))
        if estado_pago is not None:
            estado_pago = estado_pago.strip().lower()
            if estado_pago not in ESTADOS_PAGO or estado_pago == "pagado":
                raise ErrorVenta("Para marcar como pagada registra el pago que falta")
            if estado_pago == "contra_entrega" and v.entrega != "domicilio":
                raise ErrorVenta("«Contra entrega» solo aplica a envíos a domicilio")
            sets.append("estado_pago=?")
            params.append(estado_pago)
        if sets:
            self.db.ejecutar(f"UPDATE ventas SET {', '.join(sets)} WHERE folio=?", params + [folio])
        return self.obtener(folio)

    def pendientes_de_cobro(self, cliente_id: Optional[int] = None) -> list[dict]:
        """Ventas activas con saldo: quién debe, cuánto, desde cuándo y para cuándo prometió pagar."""
        hoy = date.today().isoformat()
        sql, params = "SELECT folio FROM ventas WHERE estado='activa' AND estado_pago<>'pagado'", []
        if cliente_id is not None:
            sql += " AND cliente_id=?"
            params.append(cliente_id)
        out = []
        for f in self.db.consultar(sql + " ORDER BY COALESCE(fecha_promesa,'9999'), folio", params):
            v = self.obtener(f["folio"])
            if v.saldo > 0.004:
                out.append({"folio": v.folio, "folio_texto": v.folio_texto, "fecha": v.fecha, "cliente": v.cliente,
                            "cliente_id": v.cliente_id, "total": v.total, "pagado": v.pagado, "saldo": v.saldo,
                            "estado_pago": v.estado_pago, "entrega": v.entrega, "fecha_promesa": v.fecha_promesa,
                            "vencido": bool(v.fecha_promesa and v.fecha_promesa < hoy), "subrogado": v.subrogado,
                            "pagos": [{"fecha": p["fecha"], "monto": p["monto"], "metodo": p["metodo"], "nota": p["nota"]} for p in v.pagos],
                            "exportada": v.exportada})
        return out

    # ---------------------------------------------------------------- cancelar
    def cancelar(self, folio: int, motivo: str = "", forzar: bool = False) -> Venta:
        """Cancela la venta y regresa las piezas al inventario (de los productos controlados).

        Si la venta ya se exportó para facturar se rechaza, salvo ``forzar=True``: en ese caso avisa
        a tu contador, porque el comprobante fiscal ya pudo haberse emitido."""
        v = self.obtener(folio)
        if not v.activa:
            raise ErrorVenta(f"La venta {v.folio_texto} ya estaba cancelada")
        if v.exportada and not forzar:
            raise ErrorVenta(f"La venta {v.folio_texto} ya se exportó para facturar; cancelarla puede dejar un "
                             "comprobante fiscal sin respaldo. Consúltalo con tu contador y, si procede, cancela "
                             "indicando que quieres forzarlo.")
        with self.db.transaccion():
            self.db.ejecutar("UPDATE ventas SET estado='cancelada', cancelada_en=?, motivo_cancelacion=? WHERE folio=?",
                             (ahora(), motivo.strip(), folio))
            devolver: dict[str, int] = defaultdict(int)
            for i in v.items:
                devolver[i["codigo"]] += i["cantidad"]
            for codigo, n in devolver.items():
                if self.inv.controlado(codigo):
                    self.inv._aplicar(codigo, n, "cancelación de venta", f"venta {folio:06d}")
        return self.obtener(folio)

    # ------------------------------------------------------------------ resumen
    def resumen(self, desde=None, hasta=None, top: int = 5, tipo: Optional[str] = None) -> dict:
        a, b = _rango(desde, hasta)
        ft, pt = (" AND tipo=?", [tipo]) if tipo else ("", [])
        fv, pv = (" AND v.tipo=?", [tipo]) if tipo else ("", [])
        fila = self.db.uno(
            "SELECT COUNT(*) n, COALESCE(SUM(total),0) t FROM ventas "
            "WHERE estado='activa' AND fecha BETWEEN ? AND ?" + ft, [a, b] + pt)
        canc = self.db.uno("SELECT COUNT(*) n FROM ventas WHERE estado='cancelada' AND fecha BETWEEN ? AND ?" + ft,
                           [a, b] + pt)
        por_pago = {f["pago"]: round(f["t"], 2) for f in self.db.consultar(
            "SELECT pago, SUM(total) t FROM ventas WHERE estado='activa' AND fecha BETWEEN ? AND ?" + ft
            + " GROUP BY pago", [a, b] + pt)}
        top_rows = self.db.consultar(
            "SELECT i.codigo, i.descripcion, SUM(i.cantidad) piezas, SUM(i.subtotal) importe "
            "FROM venta_items i JOIN ventas v ON v.folio=i.folio "
            "WHERE v.estado='activa' AND v.fecha BETWEEN ? AND ?" + fv
            + " GROUP BY i.codigo, i.descripcion ORDER BY piezas DESC, i.codigo LIMIT ?", [a, b] + pv + [top])
        n, t = fila["n"], round(fila["t"], 2)
        desc = self.db.uno("SELECT COALESCE(SUM(descuento),0) d FROM ventas WHERE estado='activa' AND fecha BETWEEN ? AND ?" + ft,
                           [a, b] + pt)["d"]
        return {"ventas": n, "canceladas": canc["n"], "total": t, "descuentos": round(desc, 2),
                "ticket_promedio": round(t / n, 2) if n else 0.0, "por_pago": por_pago,
                "mas_vendidos": [dict(r) for r in top_rows]}

    # -------------------------------------------------- datos para la factura
    def datos_negocio(self) -> dict:
        return {
            "nombre": self.db.get_meta("negocio_nombre", "TLAPALERIA OCAMPO"),
            "direccion": self.db.get_meta("negocio_direccion", ""),
            "telefono": self.db.get_meta("negocio_telefono", ""),
            "rfc": self.db.get_meta("negocio_rfc", ""),
            "cp": self.db.get_meta("negocio_cp", ""),
            "iva_tasa": float(self.db.get_meta("iva_tasa", "0.16")),             # los precios ya incluyen IVA
            "descuento_efectivo": float(self.db.get_meta("descuento_efectivo", "0.08")),
            "ticket_ancho": int(self.db.get_meta("ticket_ancho", "80")),
            "nombre_programa": self.db.get_meta("nombre_programa", "TlapOS"),
            "logo_version": self.app.marca.version(),              # '' = sin logo; cambia cuando el root sube otro
        }

    def guardar_datos_negocio(self, *, nombre: Optional[str] = None, direccion: Optional[str] = None,
                              telefono: Optional[str] = None, rfc: Optional[str] = None, cp: Optional[str] = None,
                              iva_tasa: Optional[float] = None, ticket_ancho: Optional[int] = None,
                              descuento_efectivo: Optional[float] = None, nombre_programa: Optional[str] = None) -> None:
        for clave, valor in (("nombre", nombre), ("direccion", direccion), ("telefono", telefono),
                             ("rfc", rfc), ("cp", cp)):
            if valor is not None:
                self.db.set_meta(f"negocio_{clave}", valor.strip())
        if iva_tasa is not None:
            if not 0 <= float(iva_tasa) < 1:
                raise ErrorVenta("La tasa de IVA va entre 0 y 1 (por ejemplo 0.16 para 16 %; 0 = sin desglose)")
            self.db.set_meta("iva_tasa", str(float(iva_tasa)))
        if nombre_programa is not None:
            nombre_programa = nombre_programa.strip()
            if not 1 <= len(nombre_programa) <= 30:
                raise ErrorVenta("El nombre del programa debe tener entre 1 y 30 caracteres")
            self.db.set_meta("nombre_programa", nombre_programa)
        if descuento_efectivo is not None:
            if not 0 <= float(descuento_efectivo) < 1:
                raise ErrorVenta("El descuento en efectivo va entre 0 y 1 (por ejemplo 0.08 para 8 %; 0 = sin descuento)")
            self.db.set_meta("descuento_efectivo", str(float(descuento_efectivo)))
        if ticket_ancho is not None:
            if int(ticket_ancho) not in (58, 80):
                raise ErrorVenta("El ancho del ticket es 58 u 80 (mm)")
            self.db.set_meta("ticket_ancho", str(int(ticket_ancho)))

    def nota_pdf(self, folio: int, ruta=None) -> str:
        """Nota de venta en hoja tamaño carta (comprobante interno, no fiscal)."""
        from .factura import generar_factura
        v = self.obtener(folio)
        destino = ruta or (self.app.rutas.salidas / f"nota_{v.folio_texto}.pdf")
        return generar_factura(v, str(destino), self.datos_negocio(), self.app.logo())

    factura_pdf = nota_pdf            # nombre anterior, se conserva por compatibilidad

    def ticket(self, folio: int, ancho: Optional[int] = None, formato: str = "pdf", ruta=None) -> str:
        """Nota de venta en formato ticket (58 u 80 mm), como PDF de rollo o como texto plano."""
        from .ticket import generar_ticket
        v = self.obtener(folio)
        negocio = self.datos_negocio()
        ancho = int(ancho or negocio["ticket_ancho"])
        ext = "txt" if formato == "txt" else "pdf"
        destino = ruta or (self.app.rutas.salidas / f"ticket_{v.folio_texto}_{ancho}mm.{ext}")
        return generar_ticket(v, str(destino), negocio, ancho, formato, self.app.logo())
