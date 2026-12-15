"""Generación de imágenes de código de barras (Code128) para insertarlas en los PDFs.

Cada ``BarcodeFactory`` crea sus imágenes en una carpeta temporal propia y las borra con
``limpiar_temp_files()``. Las imágenes se reutilizan si se pide el mismo texto con la misma
configuración (los catálogos repiten muchos códigos de subtipo).
"""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
from typing import Optional

import barcode
from barcode.writer import ImageWriter

log = logging.getLogger(__name__)


class BarcodeFactory:
    def __init__(self, catalogo):
        self.cat = catalogo
        self._dir: Optional[str] = None
        self._cache: dict[tuple, Optional[str]] = {}

    # ------------------------------------------------------------- interno
    def _carpeta(self) -> str:
        if self._dir is None or not os.path.isdir(self._dir):
            self._dir = tempfile.mkdtemp(prefix="tlapalero_bc_")
        return self._dir

    def _nueva_ruta_base(self) -> str:
        fd, path = tempfile.mkstemp(suffix=".png", dir=self._carpeta())
        os.close(fd)
        return path[:-4]

    def _renderizar(self, texto: str, config: dict) -> Optional[str]:
        code128 = barcode.get("code128", texto, writer=ImageWriter())
        ruta_base = self._nueva_ruta_base()
        code128.save(ruta_base, config)
        for ext in (".png", ".PNG"):
            if os.path.exists(ruta_base + ext):
                return ruta_base + ext
        return None

    # ------------------------------------------------------------ interfaz
    def generar_codigo_barras_con_texto(self, texto) -> Optional[str]:
        try:
            texto = str(texto).strip().upper()
            config = dict(self.cat.CONFIG_BARCODE)
            config["text"] = texto
            clave = ("texto", texto, tuple(sorted(config.items(), key=lambda kv: kv[0])))
            if clave not in self._cache:
                self._cache[clave] = self._renderizar(texto, config)
            return self._cache[clave]
        except Exception as e:  # noqa: BLE001 - el PDF debe seguir aunque falle un código
            log.warning("Error generando código de barras: %s", e)
            return None

    def generar_codigo_barras_personalizado(self, texto) -> Optional[str]:
        return self.generar_codigo_barras_con_texto(texto)

    def generar_codigo_barras_subtipo(self, material_codigo, subtipo_codigo) -> Optional[str]:
        try:
            texto = self.cat.generar_texto_subtipo_legible(material_codigo, subtipo_codigo)
            config = dict(self.cat.CONFIG_BARCODE_SUBTIPO)
            clave = ("subtipo", texto, tuple(sorted(config.items(), key=lambda kv: kv[0])))
            if clave not in self._cache:
                self._cache[clave] = self._renderizar(texto, config)
            return self._cache[clave]
        except Exception as e:  # noqa: BLE001
            log.warning("Error generando código de barras de subtipo: %s", e)
            return None

    def limpiar_temp_files(self) -> None:
        self._cache.clear()
        if self._dir and os.path.isdir(self._dir):
            shutil.rmtree(self._dir, ignore_errors=True)
        self._dir = None
