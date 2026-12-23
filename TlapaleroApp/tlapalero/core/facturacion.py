"""Preparación para facturar (la app NO emite CFDI: exporta los datos para la app que sí lo hace).

Dos salidas, ambas en CSV, Excel (.xlsx) o JSON:

* **Facturas**: las ventas marcadas «Factura», un renglón por concepto, con los datos fiscales del cliente
  tal como estaban al vender.
* **Público general**: las ventas SIN factura que aún no se han incluido en un corte. Se resumen (total,
  por día, por forma de pago) para la factura global; al marcar el corte quedan registradas y no vuelven
  a aparecer. Se puede deshacer un corte.

Antes de usar los datos en el timbrado, tu contador / la app de facturación deben validarlos. En particular:
* Los precios se asumen CON IVA incluido; la tasa sale de «Datos del negocio». Con tasa 0 se exporta sin desglose
  (y se advierte). Aún no existen productos exentos o a tasa 0 por separado.
* Las claves SAT (producto/servicio, unidad, forma de pago) son **sugerencias**; la clave de producto va vacía.
"""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from ..storage.negocio_store import ahora
from .carteras import RFC_GENERICOS, escribir_tabla
from .ventas import ErrorVenta, _rango

FORMATOS = ("csv", "xlsx", "json")
# Sugerencias; ajusta con tu contador (p. ej. «tarjeta» puede ser crédito 04 o débito 28).
FORMA_PAGO_SAT = {"efectivo": "01", "transferencia": "03", "tarjeta": "04", "otro": "99"}
PUBLICO_GENERAL = {"rfc": RFC_GENERICOS[0], "nombre": "PUBLICO EN GENERAL", "regimen_fiscal": "616",
                   "uso_cfdi": "S01"}


@dataclass
class ResultadoExportacion:
    ventas: int = 0
    total: float = 0.0
    archivos: list[str] = field(default_factory=list)
    advertencias: list[str] = field(default_factory=list)
    corte_id: Optional[int] = None

    @property
    def vacio(self) -> bool:
        return self.ventas == 0


def _desglose(total: float, tasa: float) -> tuple[float, float]:
    """(base sin IVA, IVA) suponiendo precios con IVA incluido."""
    if tasa <= 0:
        return round(total, 2), 0.0
    base = round(total / (1 + tasa), 2)
    return base, round(total - base, 2)


class ServicioFacturacion:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio
        self.ventas = app.ventas

    # --------------------------------------------------------------- pendientes
    def _pendientes(self, tipo: str, desde, hasta) -> list:
        a, b = _rango(desde, hasta)
        col = "corte_id" if tipo == "publico" else "exportada_en"
        filas = self.db.consultar(
            f"SELECT folio FROM ventas WHERE tipo=? AND estado='activa' AND {col} IS NULL "
            "AND fecha BETWEEN ? AND ? ORDER BY folio", (tipo, a, b))
        return [self.ventas.obtener(f["folio"]) for f in filas]

    def resumen_pendiente(self, desde=None, hasta=None) -> dict:
        """Lo que está por facturar: ventas de público general sin corte y facturas sin exportar."""
        tasa = self.ventas.datos_negocio()["iva_tasa"]
        out = {}
        for tipo in ("publico", "factura"):
            vs = self._pendientes(tipo, desde, hasta)
            total = round(sum(v.total for v in vs), 2)
            base, iva = _desglose(total, tasa)
            out[tipo] = {"ventas": len(vs), "total": total, "subtotal": base, "iva": iva,
                         "primera": vs[0].fecha if vs else None, "ultima": vs[-1].fecha if vs else None}
        return out

    # ---------------------------------------------------------------- escritura
    @staticmethod
    def _escribir(base: Path, formato: str, hojas: dict[str, list[dict]]) -> list[str]:
        if formato not in FORMATOS:
            raise ErrorVenta(f"Formato no soportado: {formato} (usa {', '.join(FORMATOS)})")
        base = Path(base)
        if base.suffix.lower() in (".csv", ".xlsx", ".json"):
            base = base.with_suffix("")
        base.parent.mkdir(parents=True, exist_ok=True)
        if formato == "json":
            ruta = base.with_suffix(".json")
            ruta.write_text(json.dumps(hojas, ensure_ascii=False, indent=2), encoding="utf-8")
            return [str(ruta)]
        if formato == "xlsx":
            from openpyxl import Workbook
            wb = Workbook()
            wb.remove(wb.active)
            for nombre, filas in hojas.items():
                ws = wb.create_sheet(nombre[:31])
                cols = list(filas[0].keys()) if filas else []
                ws.append(cols)
                for f in filas:
                    ws.append([f.get(c, "") for c in cols])
                for i, c in enumerate(cols, start=1):
                    ancho = max([len(str(c))] + [len(str(f.get(c, ""))) for f in filas[:300]]) + 2
                    ws.column_dimensions[ws.cell(1, i).column_letter].width = min(ancho, 50)
            ruta = base.with_suffix(".xlsx")
            wb.save(ruta)
            return [str(ruta)]
        rutas = []
        for nombre, filas in hojas.items():
            ruta = Path(f"{base}_{nombre.lower()}.csv") if len(hojas) > 1 else base.with_suffix(".csv")
            escribir_tabla(ruta, filas, list(filas[0].keys()) if filas else ["(sin datos)"])
            rutas.append(str(ruta))
        return rutas

    # ----------------------------------------------------------------- facturas
    def exportar_facturas(self, base, formato: str = "xlsx", desde=None, hasta=None,
                          solo_pendientes: bool = True, marcar: bool = False) -> ResultadoExportacion:
        """Un renglón por concepto de cada venta «Factura». ``marcar`` las registra como exportadas."""
        res = ResultadoExportacion()
        tasa = self.ventas.datos_negocio()["iva_tasa"]
        if solo_pendientes:
            ventas = self._pendientes("factura", desde, hasta)
        else:
            ventas = [v for v in self.ventas.listar(desde, hasta, incluir_canceladas=False, limite=10_000_000,
                                                    tipo="factura")][::-1]
        if not ventas:
            return res
        if tasa <= 0:
            res.advertencias.append("La tasa de IVA es 0: los importes salen sin desglose. "
                                    "Configúrala en «Datos del negocio» antes de usarlos para timbrar.")
        filas = []
        for v in sorted(ventas, key=lambda x: x.folio):
            c = v.cliente_fiscal or {}
            falta, rec = self.app.clientes.faltantes_factura(c) if c else (["cliente"], [])
            if falta or rec:
                res.advertencias.append(f"Venta {v.folio_texto} ({c.get('nombre', '?')}): faltan "
                                        + ", ".join(falta + rec))
            for it in v.items:
                base_, iva = _desglose(it["subtotal"], tasa)
                filas.append({
                    "folio": v.folio_texto, "fecha": v.fecha,
                    "rfc_receptor": c.get("rfc", ""), "nombre_receptor": c.get("razon_social") or c.get("nombre", ""),
                    "cp_receptor": c.get("cp_fiscal", ""), "regimen_fiscal_receptor": c.get("regimen_fiscal", ""),
                    "uso_cfdi": c.get("uso_cfdi", ""), "email_receptor": c.get("email", ""),
                    "forma_pago": v.pago, "forma_pago_sat_sugerida": FORMA_PAGO_SAT.get(v.pago, "99"),
                    "metodo_pago_sugerido": "PUE",
                    "clave_prod_serv": "", "clave_unidad_sugerida": "H87", "unidad": "Pieza",
                    "codigo": it["codigo"], "descripcion": it["descripcion"], "cantidad": it["cantidad"],
                    "valor_unitario": round(base_ / it["cantidad"], 6), "importe": base_,
                    "iva": iva, "total_concepto": round(it["subtotal"], 2),
                    "datos_completos": "NO" if falta or rec else "SI",
                })
        resumen = [{"ventas": len(ventas), "subtotal": round(sum(f["importe"] for f in filas), 2),
                    "iva": round(sum(f["iva"] for f in filas), 2), "total": round(sum(v.total for v in ventas), 2),
                    "tasa_iva": tasa, "generado": ahora()}]
        res.archivos = self._escribir(Path(base), formato, {"Conceptos": filas, "Resumen": resumen})
        res.ventas, res.total = len(ventas), round(sum(v.total for v in ventas), 2)
        if marcar:
            with self.db.transaccion():
                for v in ventas:
                    self.db.ejecutar("UPDATE ventas SET exportada_en=? WHERE folio=?", (ahora(), v.folio))
        return res

    # ---------------------------------------------------------- público general
    def exportar_publico_general(self, base, formato: str = "xlsx", desde=None, hasta=None,
                                 marcar_corte: bool = False) -> ResultadoExportacion:
        """Resumen de las ventas SIN factura aún no incluidas en un corte (base de la factura global)."""
        res = ResultadoExportacion()
        ventas = self._pendientes("publico", desde, hasta)
        if not ventas:
            return res
        neg = self.ventas.datos_negocio()
        tasa = neg["iva_tasa"]
        if tasa <= 0:
            res.advertencias.append("La tasa de IVA es 0: los importes salen sin desglose. "
                                    "Configúrala en «Datos del negocio» antes de usarlos para timbrar.")
        if not neg["cp"]:
            res.advertencias.append("Falta el código postal del negocio (el CFDI global lo suele requerir).")
        total = round(sum(v.total for v in ventas), 2)
        sub, iva = _desglose(total, tasa)
        por_dia: dict[str, float] = defaultdict(float)
        por_pago: dict[str, float] = defaultdict(float)
        for v in ventas:
            por_dia[v.fecha[:10]] += v.total
            por_pago[v.pago] += v.total
        resumen = [{
            "periodo_desde": ventas[0].fecha[:10], "periodo_hasta": ventas[-1].fecha[:10], "ventas": len(ventas),
            "folio_inicial": ventas[0].folio_texto, "folio_final": ventas[-1].folio_texto,
            "subtotal": sub, "iva": iva, "total": total, "tasa_iva": tasa,
            "rfc_receptor_sugerido": PUBLICO_GENERAL["rfc"], "nombre_receptor_sugerido": PUBLICO_GENERAL["nombre"],
            "regimen_receptor_sugerido": PUBLICO_GENERAL["regimen_fiscal"], "uso_cfdi_sugerido": PUBLICO_GENERAL["uso_cfdi"],
            "cp_emisor": neg["cp"], "generado": ahora()}]
        dias = []
        for d, t in sorted(por_dia.items()):
            b, i = _desglose(t, tasa)
            dias.append({"fecha": d, "ventas": sum(1 for v in ventas if v.fecha[:10] == d),
                         "subtotal": b, "iva": i, "total": round(t, 2)})
        pagos = [{"forma_pago": p, "forma_pago_sat_sugerida": FORMA_PAGO_SAT.get(p, "99"),
                  "total": round(t, 2)} for p, t in sorted(por_pago.items())]
        detalle = []
        for v in ventas:
            b, i = _desglose(v.total, tasa)
            detalle.append({"folio": v.folio_texto, "fecha": v.fecha, "forma_pago": v.pago,
                            "subtotal": b, "iva": i, "total": round(v.total, 2)})
        res.archivos = self._escribir(Path(base), formato, {"Resumen": resumen, "PorDia": dias,
                                                            "PorPago": pagos, "Ventas": detalle})
        res.ventas, res.total = len(ventas), total
        if marcar_corte:
            with self.db.transaccion():
                cur = self.db.ejecutar(
                    "INSERT INTO cortes(fecha, desde, hasta, ventas, total, archivo) VALUES(?,?,?,?,?,?)",
                    (ahora(), ventas[0].fecha[:10], ventas[-1].fecha[:10], len(ventas), total, res.archivos[0]))
                res.corte_id = cur.lastrowid
                for v in ventas:
                    self.db.ejecutar("UPDATE ventas SET corte_id=? WHERE folio=?", (res.corte_id, v.folio))
        return res

    # ------------------------------------------------------------------- cortes
    def cortes(self) -> list[dict]:
        return [dict(f) for f in self.db.consultar("SELECT * FROM cortes ORDER BY id DESC")]

    def deshacer_corte(self, corte_id: int) -> int:
        """Libera las ventas del corte para que vuelvan a salir como pendientes."""
        if self.db.uno("SELECT 1 FROM cortes WHERE id=?", (corte_id,)) is None:
            raise ErrorVenta(f"No existe el corte {corte_id}")
        with self.db.transaccion():
            n = self.db.ejecutar("UPDATE ventas SET corte_id=NULL WHERE corte_id=?", (corte_id,)).rowcount
            self.db.ejecutar("DELETE FROM cortes WHERE id=?", (corte_id,))
        return n

    def desmarcar_factura(self, folio: int) -> None:
        """Quita la marca de «exportada» de una factura (para volver a exportarla)."""
        self.db.ejecutar("UPDATE ventas SET exportada_en=NULL WHERE folio=? AND tipo='factura'", (folio,))
