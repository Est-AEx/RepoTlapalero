"""Preparación para facturar (la app NO emite CFDI: exporta los datos para la app que sí lo hace).

Dos salidas, ambas en CSV, Excel (.xlsx) o JSON:

* **Facturas**: las ventas marcadas «Factura», un renglón por concepto, con los datos fiscales del cliente
  tal como estaban al vender.
* **Público general**: las ventas SIN factura que aún no se han incluido en un corte. Se resumen (total,
  por día, por forma de pago) para la factura global; al marcar el corte quedan registradas y no vuelven
  a aparecer. Se puede deshacer un corte.

Antes de usar los datos en el timbrado, tu contador / la app de facturación deben validarlos. En particular:
* Los precios se asumen CON IVA incluido (tasa en «Datos del negocio», por defecto 16 %). Con tasa 0 se exporta sin
  desglose (y se advierte). Aún no existen productos exentos o a tasa 0 por separado.
* El descuento por pago en efectivo se exporta por concepto: ``importe`` es antes del descuento, ``descuento`` lo resta
  y el IVA se calcula sobre la base ya descontada (como pide el CFDI). Todo sin IVA salvo ``total_concepto``.
* Las claves SAT (ver ``core/sat.py``) son sugeridas: el archivo indica su confianza y los conceptos dudosos se avisan.
"""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from ..storage.negocio_store import ahora
from datetime import datetime

from .carteras import escribir_tabla
from .sat import (FORMA_PAGO_APP, METODO_PAGO, OBJETO_IMPUESTO, PUBLICO_GENERAL, informacion_global)
from .ventas import ErrorVenta, _rango

FORMATOS = ("csv", "xlsx", "json")


@dataclass
class ResultadoExportacion:
    ventas: int = 0
    total: float = 0.0
    archivos: list[str] = field(default_factory=list)
    advertencias: list[str] = field(default_factory=list)
    corte_id: Optional[int] = None
    pendientes_pago: list[dict] = field(default_factory=list)      # ventas incluidas que aún tienen saldo por cobrar
    reexportadas: int = 0                                           # de las incluidas, cuántas ya se habían exportado antes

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

    # ----------------------------------------------------------------- cálculo
    def _concepto(self, v, it: dict, tasa: float) -> dict:
        """Importes de un renglón: bruto sin IVA, descuento sin IVA, base, IVA y total (con IVA y ya descontado)."""
        sub, d = it["subtotal"], it.get("descuento", 0.0)
        neto = round(sub - d, 2)
        base = round(neto / (1 + tasa), 2) if tasa > 0 else neto
        bruto = round(sub / (1 + tasa), 2) if tasa > 0 else round(sub, 2)
        return {"bruto": bruto, "descuento": round(bruto - base, 2), "base": base, "iva": round(neto - base, 2), "total": neto}

    def _conceptos(self, ventas, tasa: float):
        """(filas planas con sus importes, advertencias de claves)."""
        filas = []
        for v in ventas:
            for it in v.items:
                k = self.app.sat.clave_para(it["codigo"])
                filas.append({"venta": v, "item": it, "sat": k, **self._concepto(v, it, tasa)})
        return filas

    def _avisos_claves(self, filas) -> list[str]:
        malas = {f["item"]["codigo"] for f in filas if f["sat"]["confianza"] in ("baja", "falta")}
        sin = {f["item"]["codigo"] for f in filas if f["sat"]["confianza"] == "falta"}
        out = []
        if sin:
            out.append(f"{len(sin)} producto(s) SIN clave de producto del SAT (ej. {sorted(sin)[0]}): complétalas en «Claves SAT».")
        if malas - sin:
            out.append(f"{len(malas - sin)} producto(s) con clave SAT de confianza BAJA (conduit): verifícalas con tu contador.")
        return out

    # ----------------------------------------------------------------- facturas
    def exportar_facturas(self, base, formato: str = "xlsx", desde=None, hasta=None,
                          solo_pendientes: bool = True, marcar: bool = False) -> ResultadoExportacion:
        """Un renglón por concepto de cada venta «Factura». ``marcar`` las registra como exportadas."""
        res = ResultadoExportacion()
        neg = self.ventas.datos_negocio()
        tasa = neg["iva_tasa"]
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
        if not neg["cp"]:
            res.advertencias.append("Falta el código postal del negocio (lugar de expedición).")
        conceptos = self._conceptos(sorted(ventas, key=lambda x: x.folio), tasa)
        for v in ventas:
            c = v.cliente_fiscal or {}
            falta, rec = self.app.clientes.faltantes_factura(c) if c else (["cliente"], [])
            if falta or rec:
                res.advertencias.append(f"Venta {v.folio_texto} ({c.get('nombre', '?')}): " + "; ".join(
                    ([f"faltan {', '.join(falta)}"] if falta else []) + rec))
        res.advertencias += self._avisos_claves(conceptos)
        completos = {v.folio: not (self.app.clientes.faltantes_factura(v.cliente_fiscal or {})[0] or
                                   self.app.clientes.faltantes_factura(v.cliente_fiscal or {})[1]) and bool(v.cliente_fiscal)
                     for v in ventas}
        filas = []
        for x in conceptos:
            v, it, k = x["venta"], x["item"], x["sat"]
            c = v.cliente_fiscal or {}
            filas.append({
                "folio": v.folio_texto, "fecha": v.fecha,
                "rfc_receptor": c.get("rfc", ""), "nombre_receptor": c.get("razon_social") or c.get("nombre", ""),
                "cp_receptor": c.get("cp_fiscal", ""), "regimen_fiscal_receptor": c.get("regimen_fiscal", ""),
                "uso_cfdi": c.get("uso_cfdi", ""), "email_receptor": c.get("email", ""),
                "lugar_expedicion": neg["cp"], "exportacion": "01",
                "forma_pago": v.pago, "forma_pago_sat": FORMA_PAGO_APP.get(v.pago, "99"), "metodo_pago": METODO_PAGO,
                "clave_prod_serv": k["clave_prod_serv"], "clave_prod_serv_descripcion": k["descripcion"],
                "clave_confianza": k["confianza"], "clave_unidad": k["clave_unidad"], "unidad": k["unidad"],
                "objeto_imp": OBJETO_IMPUESTO,
                "codigo": it["codigo"], "descripcion": it["descripcion"], "cantidad": it["cantidad"],
                "valor_unitario": round(x["bruto"] / it["cantidad"], 6), "importe": x["bruto"], "descuento": x["descuento"],
                "base_iva": x["base"], "iva_impuesto": "002", "iva_tasa_o_cuota": f"{tasa:.6f}", "iva": x["iva"],
                "total_concepto": x["total"], "datos_completos": "SI" if completos[v.folio] else "NO",
                "estado_pago": v.estado_pago, "saldo_pendiente": v.saldo, "fecha_promesa_pago": v.fecha_promesa or "",
                "ya_exportada": "SI" if v.exportaciones else "NO", "veces_exportada": v.exportaciones})
        resumen = [{"ventas": len(ventas), "importe": round(sum(f["importe"] for f in filas), 2),
                    "descuento": round(sum(f["descuento"] for f in filas), 2),
                    "subtotal": round(sum(f["base_iva"] for f in filas), 2), "iva": round(sum(f["iva"] for f in filas), 2),
                    "total": round(sum(v.total for v in ventas), 2), "tasa_iva": tasa, "lugar_expedicion": neg["cp"],
                    "generado": ahora()}]
        res.archivos = self._escribir(Path(base), formato, {"Conceptos": filas, "Resumen": resumen})
        res.ventas, res.total = len(ventas), round(sum(v.total for v in ventas), 2)
        res.reexportadas = sum(1 for v in ventas if v.exportaciones)
        res.pendientes_pago = [{"folio": v.folio, "folio_texto": v.folio_texto, "cliente": v.cliente, "total": v.total, "saldo": v.saldo,
                                "estado_pago": v.estado_pago, "fecha_promesa": v.fecha_promesa} for v in ventas if v.pendiente_de_pago]
        if res.reexportadas:
            res.advertencias.append(f"{res.reexportadas} de estas ventas ya se habían exportado antes (columna «ya_exportada»).")
        if res.pendientes_pago:
            res.advertencias.append(f"{len(res.pendientes_pago)} venta(s) todavía tienen pago pendiente; puedes corregir su fecha o registrar pagos "
                                    "desde «Pagos pendientes».")
        if marcar:
            with self.db.transaccion():
                for v in ventas:
                    self.db.ejecutar("UPDATE ventas SET exportada_en=?, exportaciones=exportaciones+1 WHERE folio=?", (ahora(), v.folio))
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
            res.advertencias.append("Falta el código postal del negocio: la factura global lo usa como código postal del receptor "
                                    "y como lugar de expedición.")
        conceptos = self._conceptos(ventas, tasa)
        res.advertencias += self._avisos_claves(conceptos)
        total = round(sum(v.total for v in ventas), 2)

        def suma(filas, campo):
            return round(sum(f[campo] for f in filas), 2)
        d0, d1 = (datetime.strptime(ventas[0].fecha[:10], "%Y-%m-%d").date(), datetime.strptime(ventas[-1].fecha[:10], "%Y-%m-%d").date())
        ig = informacion_global(d0, d1)
        if ig["advertencia"]:
            res.advertencias.append(ig["advertencia"])
        resumen = [{
            "periodo_desde": ventas[0].fecha[:10], "periodo_hasta": ventas[-1].fecha[:10], "ventas": len(ventas),
            "folio_inicial": ventas[0].folio_texto, "folio_final": ventas[-1].folio_texto,
            "importe": suma(conceptos, "bruto"), "descuento": suma(conceptos, "descuento"), "subtotal": suma(conceptos, "base"),
            "iva": suma(conceptos, "iva"), "total": total, "tasa_iva": tasa,
            "rfc_receptor": PUBLICO_GENERAL["rfc"], "nombre_receptor": PUBLICO_GENERAL["nombre"],
            "regimen_fiscal_receptor": PUBLICO_GENERAL["regimen_fiscal"], "uso_cfdi": PUBLICO_GENERAL["uso_cfdi"],
            "cp_receptor_y_lugar_expedicion": neg["cp"], "exportacion": "01", "metodo_pago": METODO_PAGO,
            "periodicidad": ig["periodicidad"], "periodicidad_texto": ig["periodicidad_texto"], "meses": ig["meses"],
            "anio": ig["anio"], "generado": ahora()}]
        # conceptos agrupados por clave SAT + unidad (así suele capturarse la factura global)
        grupos: dict[tuple, dict] = {}
        for x in conceptos:
            k = x["sat"]
            g = grupos.setdefault((k["clave_prod_serv"], k["clave_unidad"]), {
                "clave_prod_serv": k["clave_prod_serv"], "clave_prod_serv_descripcion": k["descripcion"],
                "clave_confianza": k["confianza"], "clave_unidad": k["clave_unidad"], "unidad": k["unidad"],
                "objeto_imp": OBJETO_IMPUESTO, "cantidad": 0, "importe": 0.0, "descuento": 0.0, "base_iva": 0.0,
                "iva_tasa_o_cuota": f"{tasa:.6f}", "iva": 0.0, "total_concepto": 0.0})
            g["cantidad"] += x["item"]["cantidad"]
            for dst, src in (("importe", "bruto"), ("descuento", "descuento"), ("base_iva", "base"), ("iva", "iva"),
                             ("total_concepto", "total")):
                g[dst] = round(g[dst] + x[src], 2)
        conceptos_agrupados = sorted(grupos.values(), key=lambda g: (g["clave_prod_serv"], g["clave_unidad"]))
        por_dia: dict[str, list] = defaultdict(list)
        por_pago: dict[str, float] = defaultdict(float)
        detalle = []
        for v in ventas:
            propios = [x for x in conceptos if x["venta"].folio == v.folio]
            por_dia[v.fecha[:10]].extend(propios)
            por_pago[v.pago] += v.total
            detalle.append({"folio": v.folio_texto, "fecha": v.fecha, "forma_pago": v.pago,
                            "forma_pago_sat": FORMA_PAGO_APP.get(v.pago, "99"), "importe": suma(propios, "bruto"),
                            "descuento": suma(propios, "descuento"), "subtotal": suma(propios, "base"),
                            "iva": suma(propios, "iva"), "total": round(v.total, 2)})
        dias = [{"fecha": d, "ventas": len({x["venta"].folio for x in fs}), "importe": suma(fs, "bruto"),
                 "descuento": suma(fs, "descuento"), "subtotal": suma(fs, "base"), "iva": suma(fs, "iva"),
                 "total": suma(fs, "total")} for d, fs in sorted(por_dia.items())]
        pagos = [{"forma_pago": p, "forma_pago_sat": FORMA_PAGO_APP.get(p, "99"), "total": round(t, 2)}
                 for p, t in sorted(por_pago.items())]
        res.archivos = self._escribir(Path(base), formato, {"Resumen": resumen, "Conceptos": conceptos_agrupados,
                                                            "PorDia": dias, "PorPago": pagos, "Ventas": detalle})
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
