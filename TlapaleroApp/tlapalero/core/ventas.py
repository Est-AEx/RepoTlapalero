"""Ventas: confirmar una venta, descontar existencias, cancelar y resumir.

Una venta se arma con la misma ``Cotizacion`` que ya usa la app (``app.nueva_cotizacion()``), así
que "cotizar" y "vender" comparten búsqueda de códigos, precios y cantidades.

Confirmar es atómico: folio, renglones y descuento de existencias se guardan en una sola transacción.
Si algo falla (por ejemplo, no alcanza una existencia), no queda nada a medias.
Los precios y nombres se **congelan** en la venta: cambiar un precio después no altera ventas pasadas.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from .inventario import Alerta, ErrorInventario
from ..storage.negocio_store import ahora

FORMAS_PAGO = ("efectivo", "tarjeta", "transferencia", "otro")


class ErrorVenta(ValueError):
    pass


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

    @property
    def activa(self) -> bool:
        return self.estado == "activa"

    @property
    def folio_texto(self) -> str:
        return f"{self.folio:06d}"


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

    # ------------------------------------------------------------------ armado
    def nueva(self):
        """Venta en preparación (una ``Cotizacion``)."""
        return self.app.nueva_cotizacion()

    # --------------------------------------------------------------- confirmar
    def confirmar(self, cot, cliente: str = "", pago: str = "efectivo", nota: str = "",
                  permitir_sin_existencia: bool = False) -> Venta:
        if not cot.items:
            raise ErrorVenta("La venta está vacía")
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

        total = round(sum(i["cantidad"] * i["precio_unitario"] for i in cot.items), 2)
        alertas: dict[str, Alerta] = {}
        with self.db.transaccion():
            cur = self.db.ejecutar(
                "INSERT INTO ventas(fecha, total, cliente, pago, nota) VALUES(?,?,?,?,?)",
                (ahora(), total, cliente.strip(), pago, nota.strip()))
            folio = cur.lastrowid
            for i in cot.items:
                self.db.ejecutar(
                    "INSERT INTO venta_items(folio, codigo, descripcion, cantidad, precio, subtotal) "
                    "VALUES(?,?,?,?,?,?)",
                    (folio, i["codigo"], i["clave_mostrar"], i["cantidad"], i["precio_unitario"],
                     round(i["cantidad"] * i["precio_unitario"], 2)))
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
        return venta

    # ---------------------------------------------------------------- consulta
    def obtener(self, folio: int) -> Venta:
        v = self.db.uno("SELECT * FROM ventas WHERE folio=?", (folio,))
        if v is None:
            raise ErrorVenta(f"No existe la venta {folio}")
        items = [dict(f) for f in self.db.consultar(
            "SELECT codigo, descripcion, cantidad, precio, subtotal FROM venta_items WHERE folio=? ORDER BY id",
            (folio,))]
        return Venta(v["folio"], v["fecha"], v["total"], v["cliente"], v["pago"], v["nota"], v["estado"], items)

    def listar(self, desde=None, hasta=None, incluir_canceladas: bool = True, limite: int = 500) -> list[Venta]:
        a, b = _rango(desde, hasta)
        sql = "SELECT folio FROM ventas WHERE fecha BETWEEN ? AND ?"
        if not incluir_canceladas:
            sql += " AND estado='activa'"
        sql += " ORDER BY folio DESC LIMIT ?"
        return [self.obtener(f["folio"]) for f in self.db.consultar(sql, (a, b, limite))]

    # ---------------------------------------------------------------- cancelar
    def cancelar(self, folio: int, motivo: str = "") -> Venta:
        """Cancela la venta y regresa las piezas al inventario (de los productos controlados)."""
        v = self.obtener(folio)
        if not v.activa:
            raise ErrorVenta(f"La venta {v.folio_texto} ya estaba cancelada")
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
    def resumen(self, desde=None, hasta=None, top: int = 5) -> dict:
        a, b = _rango(desde, hasta)
        fila = self.db.uno(
            "SELECT COUNT(*) n, COALESCE(SUM(total),0) t FROM ventas "
            "WHERE estado='activa' AND fecha BETWEEN ? AND ?", (a, b))
        canc = self.db.uno("SELECT COUNT(*) n FROM ventas WHERE estado='cancelada' AND fecha BETWEEN ? AND ?", (a, b))
        por_pago = {f["pago"]: round(f["t"], 2) for f in self.db.consultar(
            "SELECT pago, SUM(total) t FROM ventas WHERE estado='activa' AND fecha BETWEEN ? AND ? GROUP BY pago",
            (a, b))}
        top_rows = self.db.consultar(
            "SELECT i.codigo, i.descripcion, SUM(i.cantidad) piezas, SUM(i.subtotal) importe "
            "FROM venta_items i JOIN ventas v ON v.folio=i.folio "
            "WHERE v.estado='activa' AND v.fecha BETWEEN ? AND ? "
            "GROUP BY i.codigo, i.descripcion ORDER BY piezas DESC, i.codigo LIMIT ?", (a, b, top))
        n, t = fila["n"], round(fila["t"], 2)
        return {"ventas": n, "canceladas": canc["n"], "total": t,
                "ticket_promedio": round(t / n, 2) if n else 0.0, "por_pago": por_pago,
                "mas_vendidos": [dict(r) for r in top_rows]}

    # -------------------------------------------------- datos para la factura
    CLAVES_NEGOCIO = ("negocio_nombre", "negocio_direccion", "negocio_telefono", "negocio_rfc")

    def datos_negocio(self) -> dict:
        return {
            "nombre": self.db.get_meta("negocio_nombre", "TLAPALERIA OCAMPO"),
            "direccion": self.db.get_meta("negocio_direccion", ""),
            "telefono": self.db.get_meta("negocio_telefono", ""),
            "rfc": self.db.get_meta("negocio_rfc", ""),
            "iva_tasa": float(self.db.get_meta("iva_tasa", "0")),
        }

    def guardar_datos_negocio(self, *, nombre: Optional[str] = None, direccion: Optional[str] = None,
                              telefono: Optional[str] = None, rfc: Optional[str] = None,
                              iva_tasa: Optional[float] = None) -> None:
        for clave, valor in (("nombre", nombre), ("direccion", direccion), ("telefono", telefono), ("rfc", rfc)):
            if valor is not None:
                self.db.set_meta(f"negocio_{clave}", valor.strip())
        if iva_tasa is not None:
            if not 0 <= float(iva_tasa) < 1:
                raise ErrorVenta("La tasa de IVA va entre 0 y 1 (por ejemplo 0.16 para 16 %; 0 = sin desglose)")
            self.db.set_meta("iva_tasa", str(float(iva_tasa)))

    def factura_pdf(self, folio: int, ruta=None) -> str:
        from .factura import generar_factura
        v = self.obtener(folio)
        destino = ruta or (self.app.rutas.salidas / f"factura_{v.folio_texto}.pdf")
        return generar_factura(v, str(destino), self.datos_negocio(), self.app.logo())
