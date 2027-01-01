"""API de negocio: TODAS las funciones del programa para clientes remotos (app móvil, escritorio conectado).

Cada petición corre con SU sesión (``app.como``), de modo que los permisos y la auditoría de los servicios se aplican igual que en el
programa de escritorio: lo que el usuario no puede hacer allá tampoco aquí (el servicio responde 403).
Las operaciones que no se pueden repetir sin efecto (venta, ajuste, cambio de precios…) aceptan ``solicitud_id``: si la red falla y la app
reintenta con el MISMO id, se devuelve la respuesta guardada en vez de ejecutar dos veces.
"""
from __future__ import annotations

import base64
import dataclasses
import json
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel

from ..core.inventario import ErrorNotaRequerida
from .errores import http_nota_requerida
from ..core.usuarios import ErrorAuth
from ..storage.negocio_store import ahora


# ------------------------------------------------------------------------------------------ modelos
class RenglonIn(BaseModel):
    codigo: str
    cantidad: int = 1


class CreditoIn(BaseModel):
    estado: str
    nota: str = ""


class DireccionIn(BaseModel):
    direccion: str
    etiqueta: str = ""
    referencia: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None


class SubrogadoIn(BaseModel):
    nombre: str
    telefono: str = ""
    notas: str = ""


class PagoIn(BaseModel):
    monto: float
    metodo: str = "efectivo"
    nota: str = ""
    solicitud_id: str = ""


class PendienteIn(BaseModel):
    fecha_promesa: Optional[str] = None
    estado_pago: Optional[str] = None


class CostoIn(BaseModel):
    costo_total: Optional[float] = None
    fecha_pago_aprox: Optional[str] = None


class CatalogoPdfIn(BaseModel):
    formato: str = "normal"                   # normal | simplificado | lista
    materiales: Optional[list[str]] = None    # códigos de material; None = todos
    mostrar_precios: bool = True
    etiqueta: str = ""


class VentaIn(BaseModel):
    items: list[RenglonIn]
    pago: str = "efectivo"
    cliente: str = ""
    cliente_id: Optional[int] = None
    nota: str = ""
    factura: bool = False
    permitir_sin_existencia: bool = False
    solicitud_id: str = ""
    entrega: str = "mostrador"
    direccion_id: Optional[int] = None
    estado_pago: str = "pagado"
    anticipo: float = 0.0
    metodo_anticipo: str = ""
    fecha_promesa: Optional[str] = None
    subrogado_id: Optional[int] = None
    confirmar_credito: bool = False


class CalculoIn(BaseModel):
    items: list[RenglonIn]
    pago: str = "efectivo"


class MotivoIn(BaseModel):
    motivo: str = ""


class CancelarIn(BaseModel):
    motivo: str = ""
    forzar: bool = False


class PrecioIn(BaseModel):
    precio: float
    solicitud_id: str = ""


class PropuestaIn(BaseModel):
    codigos: Optional[list[str]] = None
    material: Optional[str] = None
    subtipo: Optional[str] = None
    medida: Optional[str] = None
    modo: str = "pct"                 # 'pct' (porcentaje) | 'fijo'
    valor: float = 0.0


class CambioPrecio(BaseModel):
    codigo: str
    nuevo: float


class AplicarPreciosIn(BaseModel):
    cambios: list[CambioPrecio]
    solicitud_id: str = ""


class NotaIn(BaseModel):
    nota: str = ""


class AjusteIn(BaseModel):
    nota: str = ""                     # nota de producto (obligatoria si el producto estaba agotado)
    delta: int
    motivo: str = "ajuste"
    permitir_negativo: bool = False
    solicitud_id: str = ""


class ControlIn(BaseModel):
    existencia: Optional[int] = None   # alta o conteo (fija la existencia)
    minimo: Optional[int] = None
    fijar_minimo: bool = False         # True: aplicar ``minimo`` (aunque sea None = usar el global)
    motivo: str = "alta / conteo"
    nota: str = ""                     # nota de producto (obligatoria si el producto es nuevo o estaba agotado)


class ValorIn(BaseModel):
    valor: int


class AceptarSugerenciasIn(BaseModel):
    codigos: Optional[list[str]] = None        # None = todas las que cambian
    solo_confianza: Optional[str] = None       # 'media' o 'alta' = ignorar las de poca confianza


class AjustesReposicionIn(BaseModel):
    servicio: Optional[float] = None
    tope_dinero: Optional[float] = None
    entrega_dias: Optional[int] = None


class MarcaIn(BaseModel):
    hecho: bool = True


class CantidadIn(BaseModel):
    cantidad: int


class RecibirIn(BaseModel):
    cantidad: Optional[int] = None
    nota: str = ""


class ExternoIn(BaseModel):
    codigo: str
    descripcion: str
    marca: str = ""
    codigo_interno: str = ""
    referencia: str = ""


class VinculoIn(BaseModel):
    codigo_interno: str


class ImportarExternosIn(BaseModel):
    filas: list[dict]
    fuente: str = "app móvil"
    mapeo: Optional[dict] = None
    simular: bool = False


class SatAjusteIn(BaseModel):
    alcance: str
    ref: str
    clave: str
    unidad: str = ""


class NegocioIn(BaseModel):
    nombre: Optional[str] = None
    direccion: Optional[str] = None
    telefono: Optional[str] = None
    rfc: Optional[str] = None
    cp: Optional[str] = None
    iva_tasa: Optional[float] = None
    ticket_ancho: Optional[int] = None
    descuento_efectivo: Optional[float] = None
    nombre_programa: Optional[str] = None


class LogoIn(BaseModel):
    imagen_base64: str


class UsuarioIn(BaseModel):
    usuario: str
    clave: str


class ClaveIn(BaseModel):
    nueva: str


class ActivoIn(BaseModel):
    activo: bool


class ExportarIn(BaseModel):
    tipo: str = "facturas"            # 'facturas' | 'publico'
    formato: str = "xlsx"
    desde: Optional[str] = None
    hasta: Optional[str] = None
    marcar: bool = False
    todas: bool = False               # True = también las ya exportadas (reexportar sin límite)
    solicitud_id: str = ""


# ------------------------------------------------------------------------------------------ utilidades
def _plano(x: Any) -> Any:
    """Dataclasses (Venta, Alerta…) y demás a JSON."""
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        d = {f.name: _plano(getattr(x, f.name)) for f in dataclasses.fields(x)}
        for extra in ("folio_texto", "texto", "pendiente_de_pago", "exportada", "activa", "bruto", "vacio"):
            if hasattr(type(x), extra):
                try:
                    d[extra] = getattr(x, extra)
                except Exception:
                    pass
        return d
    if isinstance(x, dict):
        return {k: _plano(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plano(v) for v in x]
    return x


def registrar(api, app, sesion_actual) -> None:
    def correr(ctx, fn: Callable[[], Any]):
        """Ejecuta ``fn`` con la sesión del usuario y traduce los errores del negocio a HTTP."""
        s, _ = ctx
        try:
            with app.como(s):
                return _plano(fn())
        except ErrorAuth as e:
            raise HTTPException(403, str(e))
        except ErrorNotaRequerida as e:
            raise http_nota_requerida(e, app)
        except KeyError as e:
            raise HTTPException(404, f"No existe: {e.args[0] if e.args else ''}")
        except ValueError as e:
            raise HTTPException(400, str(e))

    def una_vez(ctx, sid: str, fn: Callable[[], Any]):
        """Como ``correr`` pero idempotente: mismo ``solicitud_id`` = misma respuesta, sin repetir el efecto."""
        sid = (sid or "").strip()
        if not sid:
            return correr(ctx, fn)
        if not (8 <= len(sid) <= 64 and sid.replace("-", "").replace("_", "").isalnum()):
            raise HTTPException(422, "solicitud_id: de 8 a 64 caracteres (letras, números, guiones)")
        s, _ = ctx
        try:
            with app.como(s), app.negocio.transaccion():
                previo = app.negocio.uno("SELECT usuario_id, respuesta FROM solicitudes WHERE id=?", (sid,))
                if previo is not None:
                    if previo["usuario_id"] != s.usuario_id:
                        raise HTTPException(409, "Esa solicitud_id ya fue usada por otro usuario")
                    r = json.loads(previo["respuesta"])
                    return {**r, "repetida": True} if isinstance(r, dict) else {"resultado": r, "repetida": True}
                res = _plano(fn())
                app.negocio.ejecutar("INSERT INTO solicitudes(id, usuario_id, creada, respuesta) VALUES(?,?,?,?)",
                                     (sid, s.usuario_id, ahora(), json.dumps(res)))
                return {**res, "repetida": False} if isinstance(res, dict) else {"resultado": res, "repetida": False}
        except ErrorAuth as e:
            raise HTTPException(403, str(e))
        except ErrorNotaRequerida as e:
            raise http_nota_requerida(e, app)
        except KeyError as e:
            raise HTTPException(404, f"No existe: {e.args[0] if e.args else ''}")
        except ValueError as e:
            raise HTTPException(400, str(e))

    def cotizacion(items: list[RenglonIn]):
        cot = app.ventas.nueva()
        for it in items:
            cot.agregar(it.codigo, it.cantidad)
        return cot

    def detalle_renglones(cot) -> list[dict]:
        ex = app.inventario.mapa_existencias()
        return [{**i, "descripcion": app.inventario.descripcion(i["codigo"]), "existencia": ex.get(i["codigo"])} for i in cot.items]

    def archivo(ruta: str, tipo: str, nombre: Optional[str] = None) -> Response:
        p = Path(ruta)
        return Response(p.read_bytes(), media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nombre or p.name}"'})

    # ================================================================ catálogo
    @api.get("/catalogo/materiales")
    def materiales(ctx=Depends(sesion_actual)):
        res = {r["material"]: r for r in app.servicio_precios.resumen_por_material()}
        return correr(ctx, lambda: [{**m, **{k: res.get(m["clave"], {}).get(k, 0) for k in ("con_precio", "sin_precio")}}
                                    for m in app.gestion.listar_materiales()])

    @api.get("/catalogo/subtipos")
    def subtipos(material: str, ctx=Depends(sesion_actual)):
        def f():
            nombres = {s["clave"]: s for s in app.gestion.listar_subtipos()}
            return [{"clave": c, "nombre": nombres.get(c, {}).get("nombre", c), "abreviatura": nombres.get(c, {}).get("abreviatura", "")}
                    for c in app.catalogo.subtipos_de_material(material.upper())]
        return correr(ctx, f)

    @api.get("/catalogo/medidas")
    def medidas(material: str, subtipo: str, ctx=Depends(sesion_actual)):
        m = material.upper()
        return correr(ctx, lambda: [{"clave": c, "texto": app.catalogo.obtener_medida_legible(m, c)}
                                    for c in app.catalogo.medidas_de_codigo(m, subtipo)])

    @api.get("/productos")
    def productos(material: Optional[str] = None, subtipo: Optional[str] = None, medida: Optional[str] = None, texto: str = "",
                  solo_sin_precio: bool = False, solo_con_existencia: bool = False, offset: int = 0, limite: int = 200,
                  ctx=Depends(sesion_actual)):
        def f():
            filas = app.servicio_precios.filas(material or None, subtipo or None, medida or None, solo_sin_precio, texto)
            ex = app.inventario.mapa_existencias()
            for r in filas:
                r["existencia"] = ex.get(r["codigo"])
            if solo_con_existencia:
                filas = [r for r in filas if (r["existencia"] or 0) > 0]
            limite_ = max(1, min(limite, 1000))
            return {"total": len(filas), "offset": max(offset, 0), "filas": filas[max(offset, 0): max(offset, 0) + limite_]}
        return correr(ctx, f)

    @api.get("/productos/{codigo}")
    def producto(codigo: str, ctx=Depends(sesion_actual)):
        def f():
            c = codigo.strip().upper()
            if not app.catalogo.es_codigo_valido(c):
                raise ValueError(f"Código inválido: {c}")
            inv = app.inventario
            return {"codigo": c, "nombre": inv.descripcion(c), "precio": app.catalogo.obtener_precio(c),
                    "clave_mostrar": app.catalogo.generar_clave_mostrar(c), "codigo_numerico": app.catalogo.obtener_codigo_numerico_con_prefijo(c),
                    "existencia": inv.existencia(c), "minimo": inv.minimo_de(c), "estado": inv.estado(c), "controlado": inv.controlado(c),
                    "sat": app.sat.clave_para(c), "codigos_externos": app.codigos_externos.de_producto(c)}
        return correr(ctx, f)

    @api.get("/buscar")
    def buscar(texto: str, limite: int = 40, ctx=Depends(sesion_actual)):
        """Búsqueda única: si lo escrito/escaneado es un código (interno o de fabricante) devuelve ese producto; si no, busca por texto."""
        def f():
            r = app.codigos_externos.resolver(texto)
            if r.reconocido:
                c = r.codigo_interno
                return {"tipo": r.tipo, "coincidencias": [{"codigo": c, "nombre": app.inventario.descripcion(c),
                                                           "precio": app.catalogo.obtener_precio(c), "existencia": app.inventario.existencia(c)}]}
            ex = app.inventario.mapa_existencias()
            filas = app.servicio_precios.filas(None, None, None, False, texto)[:max(1, min(limite, 200))]
            return {"tipo": "texto", "mensaje": r.mensaje if r.tipo in ("desconocido", "invalido") else "",
                    "coincidencias": [{**x, "existencia": ex.get(x["codigo"])} for x in filas]}
        return correr(ctx, f)

    # ================================================================ precios
    @api.put("/precios/{codigo}")
    def fijar_precio(codigo: str, d: PrecioIn, ctx=Depends(sesion_actual)):
        return una_vez(ctx, d.solicitud_id, lambda: {"lote": app.servicio_precios.establecer(codigo.upper(), d.precio, "app móvil")})

    @api.post("/precios/propuesta")
    def propuesta(d: PropuestaIn, ctx=Depends(sesion_actual)):
        def f():
            p = app.servicio_precios
            codigos = d.codigos if d.codigos is not None else p.codigos_alcance(d.material, d.subtipo, d.medida)
            if d.modo == "pct":
                return p.proponer_porcentaje(codigos, d.valor)
            if d.modo == "fijo":
                return p.proponer_precio_fijo(codigos, d.valor)
            raise ValueError("modo: 'pct' o 'fijo'")
        return correr(ctx, f)

    @api.post("/precios/aplicar")
    def aplicar_precios(d: AplicarPreciosIn, ctx=Depends(sesion_actual)):
        def f():
            prop = app.servicio_precios.proponer_desde_diccionario({c.codigo.upper(): c.nuevo for c in d.cambios})
            return {"lote": app.servicio_precios.aplicar(prop, "app móvil"), "cambiados": sum(1 for f in prop if f["cambia"])}
        return una_vez(ctx, d.solicitud_id, f)

    @api.post("/precios/deshacer")
    def deshacer_precios(ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {"revertidos": app.servicio_precios.deshacer()})

    # ================================================================ cotizar y vender
    @api.post("/cotizaciones/calcular")
    def cotizar(d: CalculoIn, ctx=Depends(sesion_actual)):
        def f():
            cot = cotizacion(d.items)
            return {**app.ventas.calcular(cot, d.pago), "renglones": detalle_renglones(cot),
                    "sin_precio": [i["codigo"] for i in cot.items if not i["precio_unitario"]],
                    "sin_existencia": [i["codigo"] for i in cot.items if (app.inventario.existencia(i["codigo"]) or 0) < i["cantidad"]
                                       and app.inventario.controlado(i["codigo"])]}
        return correr(ctx, f)

    @api.post("/cotizaciones/pdf")
    def cotizacion_pdf(d: CalculoIn, ctx=Depends(sesion_actual)):
        def f():
            cot = cotizacion(d.items)
            ruta = Path(tempfile.mkdtemp()) / "cotizacion.pdf"
            cot.a_pdf(str(ruta))
            return {"ruta": str(ruta)}
        r = correr(ctx, f)
        return archivo(r["ruta"], "application/pdf", "cotizacion.pdf")

    _generando_catalogo = threading.Lock()

    # ---------------------------------------------------- clientes: crédito, direcciones (mapa) y subrogados
    @api.put("/clientes/{id_}/credito")
    def cliente_credito(id_: int, d: CreditoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.clientes.cambiar_credito(id_, d.estado, d.nota))

    @api.get("/clientes/{id_}/direcciones")
    def cliente_direcciones(id_: int, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.clientes.direcciones(id_))

    @api.post("/clientes/{id_}/direcciones")
    def cliente_direccion_nueva(id_: int, d: DireccionIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.clientes.direccion(app.clientes.agregar_direccion(id_, **d.model_dump())))

    @api.put("/direcciones/{dir_id}")
    def direccion_editar(dir_id: int, d: DireccionIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.clientes.actualizar_direccion(dir_id, **d.model_dump()))

    @api.delete("/direcciones/{dir_id}")
    def direccion_quitar(dir_id: int, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.clientes.quitar_direccion(dir_id), {"ok": True})[1])

    @api.get("/clientes/{id_}/subrogados")
    def cliente_subrogados(id_: int, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.clientes.subrogados(id_))

    @api.post("/clientes/{id_}/subrogados")
    def cliente_subrogado_nuevo(id_: int, d: SubrogadoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.clientes.subrogado(app.clientes.agregar_subrogado(id_, **d.model_dump())))

    @api.put("/subrogados/{sub_id}")
    def subrogado_editar(sub_id: int, d: SubrogadoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.clientes.actualizar_subrogado(sub_id, **d.model_dump()))

    @api.delete("/subrogados/{sub_id}")
    def subrogado_quitar(sub_id: int, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.clientes.quitar_subrogado(sub_id), {"ok": True})[1])

    # ------------------------------------------------------------ pagos pendientes (clientes y proveedores)
    @api.post("/ventas/{folio}/pagos")
    def venta_pago(folio: int, d: PagoIn, ctx=Depends(sesion_actual)):
        return una_vez(ctx, d.solicitud_id, lambda: app.ventas.registrar_pago(folio, d.monto, d.metodo, d.nota))

    @api.put("/ventas/{folio}/pendiente")
    def venta_pendiente(folio: int, d: PendienteIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.ventas.actualizar_pendiente(folio, d.fecha_promesa, d.estado_pago))

    @api.delete("/pagos/{pago_id}")
    def pago_anular(pago_id: int, motivo: str = "", ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.ventas.anular_pago(pago_id, motivo))

    @api.get("/pagos/pendientes")
    def pagos_pendientes(cliente_id: Optional[int] = None, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {"clientes": app.pagos.deudas_clientes(cliente_id), "proveedores": app.pagos.deudas_proveedores(),
                                    "resumen": app.pagos.resumen()})

    @api.get("/pagos/proveedores")
    def pagos_proveedores(proveedor_id: Optional[int] = None, todos: bool = False, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.pagos.deudas_proveedores(proveedor_id, solo_pendientes=not todos))

    @api.get("/pedidos/{oid}/pago")
    def pedido_pago(oid: int, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.pagos.ficha_orden(oid))

    @api.put("/pedidos/{oid}/costo")
    def pedido_costo(oid: int, d: CostoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.pagos.fijar_costo(oid, d.costo_total, d.fecha_pago_aprox))

    @api.post("/pedidos/{oid}/pagos")
    def pedido_pagar(oid: int, d: PagoIn, ctx=Depends(sesion_actual)):
        return una_vez(ctx, d.solicitud_id, lambda: app.pagos.pagar_orden(oid, d.monto, d.metodo, d.nota))

    @api.post("/catalogo/pdf")
    def catalogo_pdf(d: CatalogoPdfIn, ctx=Depends(sesion_actual)):
        """Genera el catálogo/lista de precios en PDF en el servidor (con las fotos del servidor) y lo devuelve. Uno a la vez."""
        if d.formato not in ("normal", "simplificado", "lista"):
            raise HTTPException(400, "formato: normal, simplificado o lista")
        if not _generando_catalogo.acquire(blocking=False):
            raise HTTPException(429, "Ya se está generando un catálogo; espera a que termine e inténtalo de nuevo")
        try:
            def f():
                app.exigir("catalogo.pdf")
                ruta = Path(tempfile.mkdtemp()) / "catalogo.pdf"
                app.generar_pdf(d.formato, materiales=[m.upper() for m in d.materiales] if d.materiales else None,
                                etiqueta=d.etiqueta, mostrar_precios=d.mostrar_precios, salida=str(ruta))
                return {"ruta": str(ruta)}
            r = correr(ctx, f)
        finally:
            _generando_catalogo.release()
        return archivo(r["ruta"], "application/pdf", f"catalogo_{d.formato}.pdf")

    @api.post("/pedidos/{oid}/cerrar")
    def cerrar_pedido(oid: int, d: MotivoIn, ctx=Depends(sesion_actual)):
        """Da el pedido por terminado aunque falte material (el proveedor ya no lo surtirá)."""
        def f():
            app.recepciones.cerrar_orden(oid, d.motivo)
            return app.recepciones.orden(oid)
        return correr(ctx, f)

    @api.post("/pedidos/{oid}/cancelar")
    def cancelar_pedido(oid: int, d: MotivoIn, ctx=Depends(sesion_actual)):
        def f():
            app.recepciones.cancelar_orden(oid, d.motivo)
            return app.recepciones.orden(oid)
        return correr(ctx, f)

    @api.post("/ventas")
    def vender(d: VentaIn, ctx=Depends(sesion_actual)):
        def f():
            cot = cotizacion(d.items)
            v = app.ventas.confirmar(cot, pago=d.pago, cliente=d.cliente, nota=d.nota, factura=d.factura, cliente_id=d.cliente_id,
                                     permitir_sin_existencia=d.permitir_sin_existencia, entrega=d.entrega, direccion_id=d.direccion_id,
                                     estado_pago=d.estado_pago, anticipo=d.anticipo, metodo_anticipo=d.metodo_anticipo,
                                     fecha_promesa=d.fecha_promesa, subrogado_id=d.subrogado_id, confirmar_credito=d.confirmar_credito)
            return {"venta": v, "alertas": [dataclasses.asdict(a) | {"texto": a.texto} for a in v.alertas]}
        return una_vez(ctx, d.solicitud_id, f)

    @api.get("/ventas")
    def ventas(desde: Optional[str] = None, hasta: Optional[str] = None, tipo: Optional[str] = None, canceladas: bool = True,
               limite: int = 200, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.ventas.listar(desde, hasta, canceladas, max(1, min(limite, 1000)), tipo))

    @api.get("/ventas/resumen")
    def resumen_ventas(desde: Optional[str] = None, hasta: Optional[str] = None, tipo: Optional[str] = None, top: int = 5,
                       ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.ventas.resumen(desde, hasta, top, tipo))

    @api.get("/ventas/{folio}")
    def venta(folio: int, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.ventas.obtener(folio))

    @api.post("/ventas/{folio}/cancelar")
    def cancelar_venta(folio: int, d: CancelarIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.ventas.cancelar(folio, d.motivo, d.forzar))

    @api.get("/ventas/{folio}/ticket")
    def ticket(folio: int, ancho: Optional[int] = None, formato: str = "txt", ctx=Depends(sesion_actual)):
        if formato not in ("txt", "pdf"):
            raise HTTPException(400, "formato: txt o pdf")
        def f():
            ruta = Path(tempfile.mkdtemp()) / f"ticket.{formato}"
            return {"ruta": app.ventas.ticket(folio, ancho, formato, str(ruta))}
        r = correr(ctx, f)
        if formato == "pdf":
            return archivo(r["ruta"], "application/pdf", f"ticket_{folio}.pdf")
        return Response(Path(r["ruta"]).read_text(encoding="utf-8"), media_type="text/plain; charset=utf-8")

    @api.get("/ventas/{folio}/nota.pdf")
    def nota(folio: int, ctx=Depends(sesion_actual)):
        def f():
            return {"ruta": app.ventas.nota_pdf(folio, str(Path(tempfile.mkdtemp()) / "nota.pdf"))}
        return archivo(correr(ctx, f)["ruta"], "application/pdf", f"nota_{folio}.pdf")

    # ================================================================ inventario
    @api.get("/inventario")
    def inventario(prefijo: str = "", solo_alertas: bool = False, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.inventario.listar(prefijo, solo_alertas))

    @api.get("/inventario/alertas")
    def alertas(ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: [dataclasses.asdict(a) | {"texto": a.texto} for a in app.inventario.alertas()])

    @api.get("/inventario/pedidos")
    def lista_pedidos(estado: Optional[str] = None, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.inventario.pedidos(estado))

    @api.get("/inventario/sugerencias")
    def sugerencias_stock(solo_cambios: bool = False, prefijo: str = "", ctx=Depends(sesion_actual)):
        """Mínimo y «gran venta» sugeridos con las ventas reales (no cambia nada hasta que se acepten)."""
        return correr(ctx, lambda: {"ajustes": app.reposicion.ajustes(),
                                    "sugerencias": app.reposicion.sugerencias(solo_cambios, prefijo)})

    @api.post("/inventario/sugerencias/aceptar")
    def aceptar_sugerencias(d: AceptarSugerenciasIn, ctx=Depends(sesion_actual)):
        if d.solo_confianza not in (None, "baja", "media", "alta"):
            raise HTTPException(400, "solo_confianza debe ser baja, media o alta")
        return correr(ctx, lambda: {"aceptadas": app.reposicion.aceptar(d.codigos, d.solo_confianza)})

    @api.put("/inventario/sugerencias/ajustes")
    def ajustes_sugerencias(d: AjustesReposicionIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.reposicion.fijar_ajustes(d.servicio, d.tope_dinero, d.entrega_dias))

    @api.put("/inventario/minimo-global")
    def minimo_global(d: ValorIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.inventario.fijar_minimo_global(d.valor), {"minimo_global": d.valor})[1])

    @api.put("/inventario/{codigo}")
    def controlar(codigo: str, d: ControlIn, ctx=Depends(sesion_actual)):
        def f():
            c, al = codigo.upper(), None
            if d.existencia is not None:
                al = app.inventario.registrar(c, d.existencia, d.minimo if d.fijar_minimo else None, d.motivo, d.nota)
            if d.fijar_minimo and d.existencia is None:
                al = app.inventario.fijar_minimo(c, d.minimo)
            return {"existencia": app.inventario.existencia(c), "minimo": app.inventario.minimo_de(c),
                    "alerta": (dataclasses.asdict(al) | {"texto": al.texto}) if al else None}
        return correr(ctx, f)

    @api.put("/inventario/{codigo}/nota")
    def fijar_nota(codigo: str, d: NotaIn, ctx=Depends(sesion_actual)):
        def f():
            app.inventario.fijar_nota(codigo.upper(), d.nota)
            return {"nota": app.inventario.nota_de(codigo.upper())}
        return correr(ctx, f)

    @api.post("/inventario/{codigo}/ajuste")
    def ajustar(codigo: str, d: AjusteIn, ctx=Depends(sesion_actual)):
        def f():
            c = codigo.upper()
            al = app.inventario.ajustar(c, d.delta, d.motivo, "app móvil", d.permitir_negativo, d.nota)
            return {"existencia": app.inventario.existencia(c), "alerta": (dataclasses.asdict(al) | {"texto": al.texto}) if al else None}
        return una_vez(ctx, d.solicitud_id, f)

    @api.delete("/inventario/{codigo}")
    def dejar_de_controlar(codigo: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.inventario.quitar(codigo.upper()), {"ok": True})[1])

    @api.get("/inventario/{codigo}/movimientos")
    def movimientos(codigo: str, limite: int = 50, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.inventario.movimientos(codigo.upper(), max(1, min(limite, 500))))

    @api.post("/inventario/{codigo}/recibir")
    def recibir(codigo: str, d: RecibirIn, ctx=Depends(sesion_actual)):
        def f():
            c = codigo.upper()
            al = app.inventario.recibir(c, d.cantidad, d.nota)
            return {"existencia": app.inventario.existencia(c), "alerta": (dataclasses.asdict(al) | {"texto": al.texto}) if al else None}
        return correr(ctx, f)

    @api.post("/inventario/pedidos/{codigo}/marcar")
    def marcar_pedido(codigo: str, d: MarcaIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.inventario.marcar_pedido(codigo.upper(), d.hecho), {"ok": True})[1])

    @api.put("/inventario/pedidos/{codigo}/cantidad")
    def cantidad_pedido(codigo: str, d: CantidadIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.inventario.cambiar_cantidad_pedido(codigo.upper(), d.cantidad), {"ok": True})[1])

    @api.delete("/inventario/pedidos/{codigo}")
    def quitar_pedido(codigo: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.inventario.quitar_pedido(codigo.upper()), {"ok": True})[1])

    # ================================================================ códigos de barras de fabricantes
    @api.get("/codigos-externos")
    def externos(texto: str = "", solo_sin_vincular: bool = False, limite: int = 300, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {**app.codigos_externos.contar(),
                                    "filas": app.codigos_externos.buscar(texto, solo_sin_vincular, max(1, min(limite, 2000)))})

    @api.post("/codigos-externos")
    def externo_nuevo(d: ExternoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {"gtin": app.codigos_externos.agregar(d.codigo, d.descripcion, d.marca, d.codigo_interno, "app móvil", d.referencia)})

    @api.put("/codigos-externos/{gtin}/vinculo")
    def externo_vincular(gtin: str, d: VinculoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.codigos_externos.vincular(gtin, d.codigo_interno), {"ok": True})[1])

    @api.delete("/codigos-externos/{gtin}/vinculo")
    def externo_desvincular(gtin: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.codigos_externos.desvincular(gtin), {"ok": True})[1])

    @api.delete("/codigos-externos/{gtin}")
    def externo_eliminar(gtin: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.codigos_externos.eliminar(gtin), {"ok": True})[1])

    @api.post("/codigos-externos/importar")
    def externos_importar(d: ImportarExternosIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.codigos_externos.importar_filas(d.filas, d.fuente, d.mapeo, d.simular))

    # ================================================================ carteras
    def _cartera(nombre: str):
        if nombre not in ("clientes", "proveedores"):
            raise HTTPException(404, "Cartera desconocida")
        return app.clientes if nombre == "clientes" else app.proveedores

    @api.get("/carteras/{nombre}")
    def cartera_lista(nombre: str, buscar: str = "", inactivos: bool = False, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: _cartera(nombre).listar(buscar, inactivos))

    @api.get("/carteras/{nombre}/{id_}")
    def cartera_uno(nombre: str, id_: int, ctx=Depends(sesion_actual)):
        def f():
            c = _cartera(nombre)
            d = c.obtener(id_)
            if nombre == "clientes":
                falta, recom = c.faltantes_factura(d)
                d = {**d, "falta_para_factura": falta, "recomendado_para_factura": recom,
                     "direcciones": c.direcciones(id_), "subrogados": c.subrogados(id_)}
            return d
        return correr(ctx, f)

    @api.post("/carteras/{nombre}")
    def cartera_crear(nombre: str, datos: dict, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {"id": _cartera(nombre).crear(**datos)})

    @api.put("/carteras/{nombre}/{id_}")
    def cartera_editar(nombre: str, id_: int, datos: dict, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (_cartera(nombre).actualizar(id_, **datos), _cartera(nombre).obtener(id_))[1])

    @api.put("/carteras/{nombre}/{id_}/activo")
    def cartera_activar(nombre: str, id_: int, d: ActivoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (_cartera(nombre).activar(id_, d.activo), {"ok": True})[1])

    # ================================================================ SAT y facturación
    @api.get("/sat/catalogos")
    def sat_catalogos(ctx=Depends(sesion_actual)):
        from ..core import sat
        return correr(ctx, lambda: {"regimenes": [{"clave": k, "nombre": v[0], "fisica": v[1], "moral": v[2]} for k, v in sat.REGIMENES.items()],
                                    "usos_cfdi": [{"clave": k, "nombre": v} for k, v in sat.USOS_CFDI.items()],
                                    "verificado": sat.VERIFICADO})

    @api.get("/sat/resumen")
    def sat_resumen(ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {"materiales": app.sat.resumen_por_material(), "cobertura": app.sat.cobertura(), "ajustes": app.sat.ajustes()})

    @api.get("/sat/clave/{codigo}")
    def sat_clave(codigo: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: app.sat.clave_para(codigo.upper()))

    @api.put("/sat/ajustes")
    def sat_fijar(d: SatAjusteIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.sat.fijar(d.alcance, d.ref, d.clave, d.unidad), {"ok": True})[1])

    @api.delete("/sat/ajustes/{alcance}/{ref}")
    def sat_quitar(alcance: str, ref: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.sat.quitar(alcance, ref.upper()), {"ok": True})[1])

    @api.get("/facturacion/pendiente")
    def fact_pendiente(desde: Optional[str] = None, hasta: Optional[str] = None, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {**app.facturacion.resumen_pendiente(desde, hasta), "cortes": app.facturacion.cortes()})

    @api.post("/facturacion/exportar")
    def fact_exportar(d: ExportarIn, ctx=Depends(sesion_actual)):
        """Genera los archivos para facturar en otra herramienta y los devuelve juntos en un .zip."""
        base = Path(tempfile.mkdtemp()) / "exportacion"
        def f():
            if d.tipo == "facturas":
                r = app.facturacion.exportar_facturas(base, d.formato, d.desde, d.hasta, not d.todas, d.marcar)
            elif d.tipo == "publico":
                r = app.facturacion.exportar_publico_general(base, d.formato, d.desde, d.hasta, d.marcar)
            else:
                raise ValueError("tipo: 'facturas' o 'publico'")
            if r.vacio:
                raise ValueError("No hay ventas por exportar en ese periodo")
            zpath = base.parent / "facturacion.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
                for a in r.archivos:
                    z.write(a, Path(a).name)
            return {"ruta": str(zpath), "ventas": r.ventas, "total": r.total, "advertencias": r.advertencias}
        r = una_vez(ctx, d.solicitud_id, f) if d.marcar else correr(ctx, f)
        resp = archivo(r["ruta"], "application/zip", "facturacion.zip")
        resp.headers["X-Ventas"], resp.headers["X-Total"] = str(r["ventas"]), str(r["total"])
        return resp

    # ================================================================ negocio / usuarios / auditoría
    @api.get("/negocio")
    def negocio(ctx=Depends(sesion_actual)):
        return correr(ctx, app.ventas.datos_negocio)

    @api.get("/negocio/logo")
    def negocio_logo(ctx=Depends(sesion_actual)):
        """Logo del negocio (PNG). Lo ven todos los usuarios; 404 si el root no ha subido ninguno."""
        datos = app.marca.logo_bytes()
        if datos is None:
            raise HTTPException(404, "El negocio no tiene logo")
        return Response(datos, media_type="image/png", headers={"Cache-Control": "private, max-age=0, must-revalidate",
                                                                "ETag": f'"{app.marca.version()}"'})

    @api.put("/negocio/logo")
    def negocio_logo_subir(d: LogoIn, ctx=Depends(sesion_actual)):
        """Solo el root. La imagen va en base64 (JSON) y se normaliza a PNG en el servidor."""
        try:
            crudo = base64.b64decode(d.imagen_base64, validate=False)
        except Exception:  # noqa: BLE001
            raise HTTPException(400, "La imagen no está en base64 válido")
        return correr(ctx, lambda: (app.marca.guardar_logo(crudo), app.ventas.datos_negocio())[1])

    @api.delete("/negocio/logo")
    def negocio_logo_quitar(ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.marca.quitar_logo(), app.ventas.datos_negocio())[1])

    @api.put("/negocio")
    def negocio_guardar(d: NegocioIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.ventas.guardar_datos_negocio(**d.model_dump(exclude_none=True)), app.ventas.datos_negocio())[1])

    @api.get("/usuarios")
    def usuarios(ctx=Depends(sesion_actual)):
        return correr(ctx, app.usuarios.listar)

    @api.post("/usuarios")
    def usuario_crear(d: UsuarioIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {"id": app.usuarios.crear(d.usuario, d.clave)})

    @api.put("/usuarios/{id_}/clave")
    def usuario_clave(id_: int, d: ClaveIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.usuarios.restablecer_clave(id_, d.nueva), {"ok": True})[1])

    @api.put("/usuarios/{id_}/activo")
    def usuario_activo(id_: int, d: ActivoIn, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: (app.usuarios.activar(id_, d.activo), {"ok": True})[1])

    @api.get("/auditoria")
    def auditoria(usuario: str = "", accion: str = "", entidad: str = "", desde: str = "", hasta: str = "", texto: str = "",
                  limite: int = 300, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: {"registros": app.auditoria.listar(usuario, accion, entidad, desde, hasta, texto, max(1, min(limite, 2000))),
                                    "usuarios": app.auditoria.usuarios_registrados()})

    @api.get("/auditoria/verificar")
    def auditoria_verificar(ctx=Depends(sesion_actual)):
        def f():
            ok, malo, total = app.auditoria.verificar()
            return {"integra": ok, "primer_registro_alterado": malo, "registros": total}
        return correr(ctx, f)

    from .rutas_rpc import registrar as _registrar_rpc
    _registrar_rpc(api, app, sesion_actual, correr, una_vez)
    from .rutas_imagenes import registrar as _registrar_imagenes
    _registrar_imagenes(api, app, sesion_actual, correr)
