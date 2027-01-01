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
import base64
import decimal
import shutil
import tempfile
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from ..core.inventario import ErrorNotaRequerida
from ..core.usuarios import ErrorAuth
from ..core.rpc_permitido import ARCHIVOS, ATRIBUTOS, EXTENSIONES_ARCHIVO, MAX_ARCHIVO, PERMITIDO
from .errores import http_nota_requerida

class LlamadaIn(BaseModel):
    servicio: str
    metodo: str
    args: list = Field(default_factory=list)
    kwargs: dict = Field(default_factory=dict)
    solicitud_id: str = ""          # opcional: repetir la misma llamada no repite el efecto


class ArchivoIn(BaseModel):
    servicio: str
    metodo: str
    args: list = Field(default_factory=list)          # los argumentos DESPUÉS del archivo
    kwargs: dict = Field(default_factory=dict)
    nombre: str                                       # nombre (sin carpeta) del archivo: su extensión decide el formato
    archivo_base64: str = ""                          # solo en las operaciones de entrada


def serializable(x: Any) -> Any:
    """Convierte el resultado de una operación a JSON puro (dataclasses, Path, fechas, conjuntos…)."""
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        d = {f.name: serializable(getattr(x, f.name)) for f in dataclasses.fields(x)}
        for extra in ("folio_texto", "texto", "pendiente_de_pago", "exportada", "activa", "bruto", "vacio"):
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


    @api.post("/rpc/archivo")
    def rpc_archivo(d: ArchivoIn, ctx=Depends(sesion_actual)):
        tipo = ARCHIVOS.get((d.servicio, d.metodo))
        if tipo is None:
            raise HTTPException(404, f"Operación no disponible: {d.servicio}.{d.metodo}")
        nombre = Path(d.nombre.replace("\\", "/")).name
        if not nombre or nombre.startswith(".") or Path(nombre).suffix.lower() not in EXTENSIONES_ARCHIVO and Path(nombre).suffix:
            raise HTTPException(400, "Nombre o tipo de archivo no permitido")
        if not all(isinstance(k, str) and not k.startswith("_") for k in d.kwargs):
            raise HTTPException(400, "Parámetros no válidos")
        if len(d.archivo_base64) > MAX_ARCHIVO * 4 // 3 + 16:
            raise HTTPException(413, "El archivo es demasiado grande")
        carpeta = Path(tempfile.mkdtemp(prefix="tlapos-rpc-"))
        try:
            ruta = carpeta / nombre
            if tipo == "entrada":
                try:
                    ruta.write_bytes(base64.b64decode(d.archivo_base64, validate=False))
                except Exception:  # noqa: BLE001
                    raise HTTPException(400, "El archivo no llegó completo")
            funcion = getattr(getattr(app, d.servicio), d.metodo)

            def ejecutar():
                try:
                    r = funcion(str(ruta), *d.args, **d.kwargs)
                except TypeError as e:
                    raise ValueError(f"Argumentos no válidos para {d.servicio}.{d.metodo}: {e}")
                salida = []
                if tipo == "salida":
                    for f in sorted(carpeta.iterdir()):
                        if f.is_file():
                            salida.append({"nombre": f.name, "base64": base64.b64encode(f.read_bytes()).decode()})
                return {"resultado": serializable(r), "archivos": salida}
            return correr(ctx, ejecutar)
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)

    @api.get("/rpc/atributo/{servicio}/{nombre}")
    def rpc_atributo(servicio: str, nombre: str, ctx=Depends(sesion_actual)):
        if nombre not in ATRIBUTOS.get(servicio, ()):
            raise HTTPException(404, f"Dato no disponible: {servicio}.{nombre}")
        return correr(ctx, lambda: {"resultado": serializable(getattr(getattr(app, servicio), nombre))})

    # ------------------------------------------------------------------ copia de lectura de la base (catálogo)
    # El escritorio conectado lee el catálogo (materiales, subtipos, medidas, colores) y los precios desde una COPIA local que
    # se vuelve a bajar cuando cambia. Todo cambio se hace en el servidor (por /rpc); la copia nunca se escribe hacia atrás.
    def _version() -> str:
        cfg = json.dumps([app.config, app.ventas.datos_negocio()], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha1((cfg + "|" + app.precios.version()).encode("utf-8")).hexdigest()[:16]

    @api.get("/sync/base/version")
    def sync_version(ctx=Depends(sesion_actual)):
        return {"version": _version()}

    @api.get("/sync/base")
    def sync_base(ctx=Depends(sesion_actual)):
        return {"version": _version(), "config": app.config, "precios": [[c, p] for c, p in app.precios.items()],
                "negocio": app.ventas.datos_negocio()}
