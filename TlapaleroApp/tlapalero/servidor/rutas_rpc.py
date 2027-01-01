"""Puerta única del servidor para el programa de ESCRITORIO conectado: ``POST /rpc``.

El escritorio llama a las mismas operaciones que usa cuando trabaja con sus datos locales
(``gestion.crear_material``, ``inventario.ajustar``, ``recepciones.registrar_llegada``…), pero aquí se ejecutan en el
servidor, con la sesión del usuario, los mismos permisos (``app.exigir``) y la misma auditoría.

Reglas de seguridad:
* SOLO se ejecuta lo que está en ``PERMITIDO`` (lista explícita; nada se descubre por nombre).
* Las operaciones que leen o escriben archivos del servidor (importar/exportar, respaldos) NO están aquí: van por
  rutas de transferencia de archivos, nunca con una ruta que mande el cliente.
* Desde la red privada (VPN) no se permite ``/rpc`` (ver ``web._REMOTO_PERMITIDO``): solo cotizar e inventario.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import decimal
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from ..core.inventario import ErrorNotaRequerida
from ..core.usuarios import ErrorAuth
from .errores import http_nota_requerida

# servicio -> operaciones que el escritorio puede pedir (los nombres son los del núcleo)
PERMITIDO: dict[str, frozenset[str]] = {
    "gestion": frozenset("""agregar_codigo_agregado asignar_sistema_a_material asignar_subtipo_a_material copiar_colores crear_material
        crear_sistema_medidas crear_subtipo editar_codigo_agregado editar_material editar_subtipo eliminar_codigo_agregado
        eliminar_config_especial eliminar_material eliminar_medida eliminar_sistema_medidas eliminar_subtipo es_material_libre
        evitar_codigo get_colores listar_materiales listar_sistemas_medidas listar_subtipos materiales_libres permitir_codigo
        restablecer_colores resumen set_color set_config_especial set_dimensiones set_margenes set_medida set_medidas_material
        set_medidas_subtipo set_orden_subtipos set_prefijo set_subtipos_con_numero set_subtipos_material siguiente_material_libre
        siguiente_subtipo_libre subtipos_libres""".split()),
    "servicio_precios": frozenset("""aplicar codigos_alcance deshacer establecer filas proponer_porcentaje proponer_precio_fijo
        resumen_por_material sin_precio""".split()),
    "inventario": frozenset("""ajustar cambiar_cantidad_pedido descripcion escanear existencia fijar_minimo fijar_minimo_global
        fijar_nota fijar_plan listar mapa_existencias marcar_pedido minimo_de nota_de pedidos quitar quitar_pedido recibir
        registrar""".split()),
    "recepciones": frozenset("""cancelar_orden cerrar_orden crear_orden log orden orden_desde_lista ordenes recordatorios
        registrar_llegada texto_recordatorio""".split()),
    "codigos_externos": frozenset("agregar actualizar buscar contar desvincular eliminar resolver vincular".split()),
    "sat": frozenset("ajustes clave_para cobertura fijar quitar resumen_por_material".split()),
    "facturacion": frozenset("cortes deshacer_corte resumen_pendiente".split()),
    "reposicion": frozenset("aceptar ajustes fijar_ajustes sugerencias".split()),
    "clientes": frozenset("actualizar activar crear listar".split()),
    "proveedores": frozenset("actualizar activar crear listar".split()),
    "usuarios": frozenset("activar cambiar_clave crear listar restablecer_clave".split()),
    "auditoria": frozenset("listar usuarios_registrados verificar".split()),
}


class LlamadaIn(BaseModel):
    servicio: str
    metodo: str
    args: list = Field(default_factory=list)
    kwargs: dict = Field(default_factory=dict)
    solicitud_id: str = ""          # opcional: repetir la misma llamada no repite el efecto


def serializable(x: Any) -> Any:
    """Convierte el resultado de una operación a JSON puro (dataclasses, Path, fechas, conjuntos…)."""
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        d = {f.name: serializable(getattr(x, f.name)) for f in dataclasses.fields(x)}
        for extra in ("folio_texto", "texto"):
            if hasattr(type(x), extra):
                try:
                    d[extra] = serializable(getattr(x, extra))
                except Exception:  # noqa: BLE001
                    pass
        return d
    if isinstance(x, dict):
        return {str(k): serializable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [serializable(v) for v in x]
    if isinstance(x, (set, frozenset)):
        return sorted((serializable(v) for v in x), key=str)
    if isinstance(x, Path):
        return str(x)
    if isinstance(x, (_dt.datetime, _dt.date)):
        return x.isoformat()
    if isinstance(x, decimal.Decimal):
        return float(x)
    if isinstance(x, bytes):
        raise ValueError("Esa operación devuelve datos binarios: usa la ruta de archivos")
    if hasattr(x, "keys") and hasattr(x, "__getitem__"):          # sqlite3.Row
        return {k: serializable(x[k]) for k in x.keys()}
    raise ValueError(f"La operación devolvió algo que no se puede enviar ({type(x).__name__})")


def registrar(api, app, sesion_actual, correr, una_vez) -> None:
    @api.post("/rpc")
    def rpc(d: LlamadaIn, ctx=Depends(sesion_actual)):
        permitidas = PERMITIDO.get(d.servicio)
        if permitidas is None or d.metodo not in permitidas:
            raise HTTPException(404, f"Operación no disponible: {d.servicio}.{d.metodo}")
        if not all(isinstance(k, str) and not k.startswith("_") for k in d.kwargs):
            raise HTTPException(400, "Parámetros no válidos")
        servicio = getattr(app, d.servicio)
        funcion = getattr(servicio, d.metodo, None)
        if not callable(funcion):
            raise HTTPException(404, f"Operación no disponible: {d.servicio}.{d.metodo}")

        def ejecutar():
            try:
                r = funcion(*d.args, **d.kwargs)
            except TypeError as e:                                   # argumentos que no corresponden a la operación
                raise ValueError(f"Argumentos no válidos para {d.servicio}.{d.metodo}: {e}")
            return {"resultado": serializable(r)}

        return una_vez(ctx, d.solicitud_id, ejecutar)


    # ------------------------------------------------------------------ copia de lectura de la base (catálogo)
    # El escritorio conectado lee el catálogo (materiales, subtipos, medidas, colores) y los precios desde una COPIA local que
    # se vuelve a bajar cuando cambia. Todo cambio se hace en el servidor (por /rpc); la copia nunca se escribe hacia atrás.
    def _version() -> str:
        cfg = json.dumps(app.config, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha1((cfg + "|" + app.precios.version()).encode("utf-8")).hexdigest()[:16]

    @api.get("/sync/base/version")
    def sync_version(ctx=Depends(sesion_actual)):
        return {"version": _version()}

    @api.get("/sync/base")
    def sync_base(ctx=Depends(sesion_actual)):
        return {"version": _version(), "config": app.config, "precios": [[c, p] for c, p in app.precios.items()]}
