"""Logo del negocio: una sola imagen, guardada junto a los datos del negocio (en el servidor) y vista por todos.

Solo el root puede subirla o quitarla. Se normaliza a PNG con transparencia y un lado máximo de ``LADO_MAX`` píxeles, de modo
que el mismo archivo sirva para la pantalla, los tickets y las facturas. Se valida de verdad que sea una imagen
(no se confía en la extensión que mande el cliente).
"""
from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
from typing import Optional

LADO_MAX = 600                 # px
TAM_MAX = 6 * 1024 * 1024      # bytes que se aceptan al subir
NOMBRE = "logo.png"


class ErrorMarca(ValueError):
    pass


class ServicioMarca:
    def __init__(self, app):
        self.app = app

    @property
    def carpeta(self) -> Path:
        return Path(self.app.rutas.datos) / "negocio"

    @property
    def ruta_propia(self) -> Path:
        return self.carpeta / NOMBRE

    def ruta_logo(self) -> Optional[str]:
        """Logo subido por el root; si no hay, el ``tlapalogo.png`` que pudiera venir con las imágenes (compatibilidad)."""
        if self.ruta_propia.is_file():
            return str(self.ruta_propia)
        for raiz in reversed(self.app.rutas.raices_imagenes):
            p = raiz / "tlapalogo.png"
            if p.exists():
                return str(p)
        return None

    def logo_bytes(self) -> Optional[bytes]:
        r = self.ruta_logo()
        try:
            return Path(r).read_bytes() if r else None
        except OSError:
            return None

    def version(self) -> str:
        """Huella corta del logo actual ('' si no hay): las apps la comparan para saber si deben volver a bajarlo."""
        datos = self.logo_bytes()
        return hashlib.sha1(datos).hexdigest()[:12] if datos else ""

    # ------------------------------------------------------------------ cambios (solo root; auditados)
    def guardar_logo(self, datos: bytes) -> str:
        if not datos:
            raise ErrorMarca("No se recibió ninguna imagen")
        if len(datos) > TAM_MAX:
            raise ErrorMarca(f"La imagen pesa demasiado (máximo {TAM_MAX // 1024 // 1024} MB)")
        from PIL import Image, UnidentifiedImageError
        try:
            with Image.open(io.BytesIO(datos)) as im:
                im.load()
                im = im.convert("RGBA")
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise ErrorMarca("El archivo no es una imagen válida (usa PNG, JPG, WEBP, GIF o BMP)") from None
        if max(im.size) > LADO_MAX:
            im.thumbnail((LADO_MAX, LADO_MAX), Image.LANCZOS)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        tmp = self.carpeta / (NOMBRE + ".tmp")
        im.save(tmp, "PNG", optimize=True)
        os.replace(tmp, self.ruta_propia)
        return self.version()

    def quitar_logo(self) -> bool:
        if not self.ruta_propia.is_file():
            return False
        self.ruta_propia.unlink()
        return True
