"""Paquete de intercambio: exportar e importar el estado de la aplicación en un solo ``.zip``.

Contenido (cada sección es opcional): ``manifest.json`` + ``datos/<seccion>.json``

=============  ==========================================================  ===========================
Sección        Qué lleva                                                   Al importar
=============  ==========================================================  ===========================
config         catálogo: materiales, subtipos, medidas, restricciones…     reemplaza (deshacible)
precios        precios por código                                          actualiza (con historial)
inventario     existencias, mínimos y mínimo global                        fija existencias
pedidos        lista de pedidos                                            agrega / actualiza
clientes       cartera de clientes (con datos fiscales)                    agrega / actualiza por RFC
proveedores    cartera de proveedores                                      agrega / actualiza por RFC
negocio        datos del negocio, IVA, ancho de ticket                     reemplaza
ventas         ventas con renglones y datos fiscales congelados            SOLO si no hay ventas aquí
=============  ==========================================================  ===========================

Antes de importar se guarda automáticamente un paquete con el estado actual en ``respaldos/``
(salvo en simulación). No incluye imágenes ni el historial de movimientos de inventario.
"""
from __future__ import annotations

import json
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from ..storage.negocio_store import ahora

FORMATO_VERSION = 1
SECCIONES = ("config", "precios", "inventario", "pedidos", "clientes", "proveedores", "codigos_externos", "negocio", "ventas")
CLAVES_NEGOCIO = ("negocio_nombre", "negocio_direccion", "negocio_telefono", "negocio_rfc", "negocio_cp",
                  "iva_tasa", "descuento_efectivo", "ticket_ancho", "nombre_programa")


class ErrorIntercambio(ValueError):
    pass


def _secciones(pedidas: Optional[Iterable[str]]) -> list[str]:
    if pedidas is None:
        return list(SECCIONES)
    pedidas = list(pedidas)
    mal = [s for s in pedidas if s not in SECCIONES]
    if mal:
        raise ErrorIntercambio(f"Sección desconocida: {', '.join(mal)} (válidas: {', '.join(SECCIONES)})")
    return [s for s in SECCIONES if s in pedidas]


class Intercambio:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    # ------------------------------------------------------------ exportación
    def _leer_seccion(self, nombre: str):
        a, db = self.app, self.db
        if nombre == "config":
            return a.config
        if nombre == "precios":
            return dict(a.precios.items())
        if nombre == "inventario":
            return {"minimo_global": a.inventario.minimo_global,
                    "productos": [{"codigo": f["codigo"], "existencia": f["existencia"],
                                   "minimo": f["minimo"] if f["minimo_propio"] else None, "nota": f["nota"]}
                                  for f in a.inventario.listar()]}
        if nombre == "pedidos":
            return [dict(f) for f in db.consultar(
                "SELECT codigo, motivo, existencia, minimo, cantidad, estado, fecha FROM pedidos ORDER BY codigo")]
        if nombre in ("clientes", "proveedores"):
            cartera = getattr(a, nombre)
            return [{k: r[k] for k in cartera.campos} | {"activo": bool(r["activo"])}
                    for r in cartera.listar(incluir_inactivos=True, limite=10_000_000)]
        if nombre == "codigos_externos":
            return [{k: f[k] for k in ("codigo", "descripcion", "marca", "referencia", "codigo_interno", "fuente")}
                    for f in a.codigos_externos.buscar(limite=10_000_000)]
        if nombre == "negocio":
            return {c: db.get_meta(c) for c in CLAVES_NEGOCIO if db.get_meta(c) is not None}
        if nombre == "ventas":
            out = []
            for f in db.consultar("SELECT * FROM ventas ORDER BY folio"):
                v = dict(f)
                v["items"] = [dict(i) for i in db.consultar(
                    "SELECT codigo, descripcion, cantidad, precio, subtotal, descuento FROM venta_items WHERE folio=? ORDER BY id",
                    (f["folio"],))]
                out.append(v)
            return {"ventas": out, "cortes": [dict(c) for c in db.consultar("SELECT * FROM cortes ORDER BY id")]}
        raise ErrorIntercambio(nombre)

    @staticmethod
    def _contar(seccion: str, d) -> int:
        if seccion == "inventario":
            return len(d.get("productos", []))
        if seccion == "ventas":
            return len(d.get("ventas", []))
        return len(d)

    def exportar(self, ruta: str | Path, secciones: Optional[Iterable[str]] = None) -> dict:
        """Crea el paquete y devuelve su manifiesto."""
        secs = _secciones(secciones)
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        datos = {s: self._leer_seccion(s) for s in secs}
        manifest = {"formato_version": FORMATO_VERSION, "aplicacion": "TlapaleroApp", "creado": ahora(),
                    "secciones": {s: self._contar(s, d) for s, d in datos.items()}}
        tmp = ruta.with_suffix(ruta.suffix + ".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            for s, d in datos.items():
                z.writestr(f"datos/{s}.json", json.dumps(d, ensure_ascii=False, indent=1))
        tmp.replace(ruta)                       # el paquete aparece completo o no aparece
        return manifest

    # ------------------------------------------------------------- importación
    @staticmethod
    def leer_manifiesto(ruta: str | Path) -> dict:
        try:
            with zipfile.ZipFile(ruta) as z:
                m = json.loads(z.read("manifest.json"))
        except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, FileNotFoundError) as e:
            raise ErrorIntercambio(f"No es un paquete válido: {e}")
        if m.get("aplicacion") != "TlapaleroApp":
            raise ErrorIntercambio("El archivo no es un paquete de TlapaleroApp")
        if int(m.get("formato_version", 0)) > FORMATO_VERSION:
            raise ErrorIntercambio("El paquete es de una versión más nueva de la aplicación; actualiza antes de importar")
        return m

    def importar(self, ruta: str | Path, secciones: Optional[Iterable[str]] = None,
                 simular: bool = False) -> dict[str, str]:
        """Importa las secciones pedidas (por defecto, todas las que traiga). Devuelve un texto por sección."""
        m = self.leer_manifiesto(ruta)
        secs = [s for s in _secciones(secciones) if s in m["secciones"]]
        if not secs:
            raise ErrorIntercambio("El paquete no contiene ninguna de las secciones pedidas")
        with zipfile.ZipFile(ruta) as z:
            datos = {s: json.loads(z.read(f"datos/{s}.json")) for s in secs}
        resultado: dict[str, str] = {}
        if not simular:
            respaldo = self.app.rutas.respaldos / f"antes_de_importar_{datetime.now():%Y%m%d_%H%M%S}.zip"
            self.exportar(respaldo)
            resultado["_respaldo"] = str(respaldo)
        for s in secs:                                  # config y precios primero: no dependen de la BD de negocio
            try:
                resultado[s] = getattr(self, f"_imp_{s}")(datos[s], simular)
            except ErrorIntercambio as e:
                resultado[s] = f"OMITIDA: {e}"
        return resultado

    # -- cada sección devuelve un texto con lo que hizo (o haría)
    def _imp_config(self, d, simular: bool) -> str:
        if not isinstance(d, dict) or not set(self.app.config) <= set(d):
            raise ErrorIntercambio("la configuración del paquete no tiene la forma esperada")
        if not simular:
            with self.app.modificar("importar paquete") as cfg:
                cfg.clear()
                cfg.update(d)
        return "configuración reemplazada" if not simular else "se reemplazaría la configuración"

    def _imp_precios(self, d, simular: bool) -> str:
        if not isinstance(d, dict):
            raise ErrorIntercambio("formato de precios inválido")
        cambios = {}
        for c, p in d.items():
            if self.app.catalogo.es_codigo_valido(c) and float(p) != self.app.precios.get(c):
                cambios[c.upper()] = float(p)
        if not simular and cambios:
            self.app.precios.set_muchos(cambios, origen="paquete")
        return f"{len(cambios)} precios {'actualizados' if not simular else 'cambiarían'} de {len(d)}"

    def _imp_inventario(self, d, simular: bool) -> str:
        inv, n, mal = self.app.inventario, 0, []
        with self.db.transaccion():
            if not simular and "minimo_global" in d:
                inv.db.set_meta("minimo_global", str(int(d["minimo_global"])))
            for p in d.get("productos", []):
                try:
                    if not simular:
                        inv.registrar(p["codigo"], p["existencia"], p.get("minimo"), "importación de paquete",
                                      p.get("nota", ""), False)
                    else:
                        inv._codigo(p["codigo"])
                    n += 1
                except ValueError as e:
                    mal.append(f"{p.get('codigo')}: {e}")
        return f"{n} productos {'fijados' if not simular else 'se fijarían'}" + (f", {len(mal)} con error ({mal[0]})" if mal else "")

    def _imp_pedidos(self, d, simular: bool) -> str:
        n = 0
        with self.db.transaccion():
            for p in d:
                if not simular:
                    self.db.ejecutar(
                        "INSERT INTO pedidos(codigo, motivo, existencia, minimo, cantidad, estado, fecha) VALUES(?,?,?,?,?,?,?) "
                        "ON CONFLICT(codigo) DO UPDATE SET motivo=excluded.motivo, existencia=excluded.existencia, "
                        "minimo=excluded.minimo, cantidad=excluded.cantidad, estado=excluded.estado",
                        (p["codigo"], p["motivo"], p["existencia"], p["minimo"], p["cantidad"], p["estado"], p["fecha"]))
                n += 1
        return f"{n} pedidos {'importados' if not simular else 'se importarían'}"

    def _imp_cartera(self, nombre: str, d, simular: bool) -> str:
        cartera = getattr(self.app, nombre)
        filas = [{k: v for k, v in f.items() if k != "activo"} for f in d]
        r = cartera.importar_filas(filas, simular=simular)
        if not simular:                                   # conserva el estado activo / inactivo del paquete
            for f in d:
                if f.get("activo") is False:
                    ex = cartera._buscar_existente(cartera._limpiar(f))
                    if ex and ex["activo"]:
                        cartera.activar(ex["id"], False)
        return r.texto

    def _imp_clientes(self, d, simular: bool) -> str:
        return self._imp_cartera("clientes", d, simular)

    def _imp_proveedores(self, d, simular: bool) -> str:
        return self._imp_cartera("proveedores", d, simular)

    def _imp_codigos_externos(self, d, simular: bool) -> str:
        r = self.app.codigos_externos.importar_filas(d, "paquete", simular=simular)
        return r.texto + (" ⚠ revisa los conflictos" if r.alarma else "")

    def _imp_negocio(self, d, simular: bool) -> str:
        if not simular:
            for c in CLAVES_NEGOCIO:
                if c in d:
                    self.db.set_meta(c, str(d[c]))
        return f"{len([c for c in CLAVES_NEGOCIO if c in d])} datos {'guardados' if not simular else 'se guardarían'}"

    def _imp_ventas(self, d, simular: bool) -> str:
        if self.db.uno("SELECT 1 FROM ventas LIMIT 1") is not None:
            raise ErrorIntercambio("ya hay ventas registradas aquí; las ventas solo se importan en una base sin ventas")
        ventas, cortes = d.get("ventas", []), d.get("cortes", [])
        if not simular:
            with self.db.transaccion():
                for c in cortes:                      # los cortes conservan su número: las ventas siguen "ya facturadas"
                    self.db.ejecutar("INSERT OR REPLACE INTO cortes(id, fecha, desde, hasta, ventas, total, archivo) "
                                     "VALUES(?,?,?,?,?,?,?)",
                                     (c["id"], c["fecha"], c["desde"], c["hasta"], c["ventas"], c["total"], c["archivo"]))
                for v in ventas:
                    self.db.ejecutar(
                        "INSERT INTO ventas(folio, fecha, total, descuento, cliente, pago, nota, estado, cancelada_en, "
                        "motivo_cancelacion, tipo, cliente_id, cliente_json, corte_id, exportada_en) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (v["folio"], v["fecha"], v["total"], v.get("descuento", 0.0), v["cliente"], v["pago"], v["nota"], v["estado"],
                         v.get("cancelada_en"), v.get("motivo_cancelacion"), v.get("tipo", "publico"),
                         None, v.get("cliente_json"), v.get("corte_id"), v.get("exportada_en")))
                    for i in v["items"]:
                        self.db.ejecutar(
                            "INSERT INTO venta_items(folio, codigo, descripcion, cantidad, precio, subtotal, descuento) VALUES(?,?,?,?,?,?,?)",
                            (v["folio"], i["codigo"], i["descripcion"], i["cantidad"], i["precio"], i["subtotal"],
                             i.get("descuento", 0.0)))
        return f"{len(ventas)} ventas y {len(cortes)} cortes {'restaurados' if not simular else 'se restaurarían'} (con sus folios)"
