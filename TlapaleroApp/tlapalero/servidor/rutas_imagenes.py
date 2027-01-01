"""Fotos de productos servidas desde el servidor (misma estructura de carpetas que el programa de escritorio).

* ``GET /imagenes/indice``                       fotos disponibles + huella (los clientes la comparan para bajar solo lo nuevo)
* ``GET /imagenes/producto/{codigo}``            foto de un producto por su código de 4 caracteres (material + subtipo + medida)
* ``GET /imagenes/subtipo/{material}/{subtipo}`` foto por material (1 carácter) y subtipo (2 caracteres)
* ``PUT /imagenes/subtipo/{material}/{subtipo}`` SOLO root: sube/reemplaza la foto con el nombre correcto
* ``GET|PUT /imagenes/agregada/{material}/{nombre}`` foto de un «código agregado» (AGREGADOS/<material>/<nombre>.*)
La carpeta de cada material se crea sola si falta. Nunca se usan rutas que mande el cliente.
"""
from __future__ import annotations

import base64
import mimetypes
import os
from pathlib import Path
from typing import Optional

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel


class ImagenIn(BaseModel):
    imagen_base64: str


def registrar(api, app, sesion_actual, correr) -> None:
    def _respuesta(ruta: Optional[str]) -> Response:
        if not ruta or not Path(ruta).is_file():
            raise HTTPException(404, "Ese producto no tiene foto")
        p = Path(ruta)
        tipo = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return Response(p.read_bytes(), media_type=tipo,
                        headers={"Cache-Control": "private, max-age=0, must-revalidate", "ETag": f'"{int(p.stat().st_mtime)}-{p.stat().st_size}"'})

    def _nombre_seguro(t: str) -> str:
        if not t or t in (".", "..") or "/" in t or "\\" in t or "\x00" in t or t.startswith("."):
            raise HTTPException(400, "Nombre no válido")
        return t

    def _decodificar(d: ImagenIn) -> bytes:
        try:
            return base64.b64decode(d.imagen_base64, validate=False)
        except Exception:  # noqa: BLE001
            raise HTTPException(400, "La imagen no está en base64 válido")

    @api.get("/imagenes/indice")
    def imagenes_indice(ctx=Depends(sesion_actual)):
        return correr(ctx, app.imagenes.indice)

    @api.get("/imagenes/producto/{codigo}")
    def imagen_de_producto(codigo: str, ctx=Depends(sesion_actual)):
        codigo = codigo.upper()
        if len(codigo) < 3:
            raise HTTPException(404, "Código no válido")
        return correr(ctx, lambda: _respuesta(app.imagenes.ruta_subtipo(codigo[0], codigo[1:3])))

    @api.get("/imagenes/subtipo/{material}/{subtipo}")
    def imagen_subtipo(material: str, subtipo: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: _respuesta(app.imagenes.ruta_subtipo(material.upper(), subtipo.upper())))

    @api.put("/imagenes/subtipo/{material}/{subtipo}")
    def imagen_subtipo_subir(material: str, subtipo: str, d: ImagenIn, ctx=Depends(sesion_actual)):
        crudo = _decodificar(d)
        return correr(ctx, lambda: {"nombre": app.imagenes.guardar_bytes(material.upper(), subtipo.upper(), crudo),
                                    "version": app.imagenes.indice()["version"]})

    @api.get("/imagenes/agregada/{material}/{nombre}")
    def imagen_agregada(material: str, nombre: str, ctx=Depends(sesion_actual)):
        return correr(ctx, lambda: _respuesta(app.imagenes.buscar_agregada(_nombre_seguro(material), _nombre_seguro(nombre))))

    @api.put("/imagenes/agregada/{material}/{nombre}")
    def imagen_agregada_subir(material: str, nombre: str, d: ImagenIn, ctx=Depends(sesion_actual)):
        crudo = _decodificar(d)
        return correr(ctx, lambda: {"nombre": app.imagenes.guardar_agregada_bytes(material, nombre, crudo),
                                    "version": app.imagenes.indice()["version"]})
