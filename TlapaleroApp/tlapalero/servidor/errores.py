"""Traducción de errores del negocio a respuestas HTTP que comparten web.py y rutas_negocio.py."""
from __future__ import annotations

from fastapi import HTTPException

from ..core.inventario import ErrorNotaRequerida


def http_nota_requerida(e: ErrorNotaRequerida, app) -> HTTPException:
    """409 con detalle estructurado: la app móvil pide las notas de producto que faltan y repite la petición."""
    return HTTPException(409, detail={
        "detalle": str(e), "codigo": "nota_requerida",
        "productos": [{"codigo": c, "descripcion": e.descripciones.get(c) or app.inventario.descripcion(c)} for c in e.codigos]})
