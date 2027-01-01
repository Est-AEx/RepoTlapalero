"""Sirve la web app (HTML/JS/CSS) desde el propio servidor: abre ``http://IP:8765/app`` en Safari y agrégala a la pantalla de inicio."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse, Response

from .iconos_web import ICONOS

CARPETA = Path(__file__).parent / "web_app"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".webmanifest": "application/manifest+json; charset=utf-8"}
PUBLICOS = ("index.html", "app.js", "estilos.css", "manifest.webmanifest")


def registrar(api: FastAPI) -> None:
    def respuesta(nombre: str) -> Response:
        if nombre in ICONOS:
            return Response(ICONOS[nombre], media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
        if nombre not in PUBLICOS:
            return Response("No encontrado", status_code=404)
        ruta = CARPETA / nombre
        return Response(ruta.read_bytes(), media_type=TIPOS[ruta.suffix], headers={"Cache-Control": "no-cache"})

    @api.get("/app", include_in_schema=False)
    def app_sin_barra():
        return RedirectResponse("/app/")

    @api.get("/app/", include_in_schema=False)
    def app_inicio():
        return respuesta("index.html")

    @api.get("/app/{nombre}", include_in_schema=False)
    def app_archivo(nombre: str):
        return respuesta(nombre)
