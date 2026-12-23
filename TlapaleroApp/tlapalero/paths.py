"""Rutas de la aplicación.

La carpeta de datos del usuario (configuración, base de precios, respaldos e
imágenes propias) vive FUERA del código para que actualizar la aplicación nunca
pise lo que el usuario ya capturó.

Orden de resolución de la carpeta de datos:
  1. Argumento explícito (--datos RUTA en la consola / en la GUI).
  2. Variable de entorno TLAPALERO_DATOS.
  3. ``TlapaleroApp/data`` (junto al código).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ_APP = Path(__file__).resolve().parent.parent          # .../TlapaleroApp
RAIZ_REPO = RAIZ_APP.parent                                # .../RepoTlapalero
PROTOTIPO = RAIZ_REPO / "BarCodeProyect"                   # prototipo original (solo lectura)


@dataclass(frozen=True)
class Rutas:
    datos: Path

    @property
    def config(self) -> Path:
        return self.datos / "config.json"

    @property
    def db(self) -> Path:
        return self.datos / "tlapalero.db"

    @property
    def db_negocio(self) -> Path:
        """Inventario, pedidos y ventas (separado de los precios para no mezclar respaldos)."""
        return self.datos / "negocio.db"

    @property
    def respaldos(self) -> Path:
        return self.datos / "respaldos"

    @property
    def imagenes(self) -> Path:
        """Imágenes propias de la app (tienen prioridad sobre las del prototipo)."""
        return self.datos / "imagenes"

    @property
    def salidas(self) -> Path:
        return self.datos / "salidas"

    @property
    def raices_imagenes(self) -> list[Path]:
        """Carpetas donde se buscan fotos, de menor a mayor prioridad."""
        raices = []
        if (PROTOTIPO / "imagenes").is_dir():
            raices.append(PROTOTIPO / "imagenes")
        raices.append(self.imagenes)
        return raices

    def asegurar(self) -> "Rutas":
        for p in (self.datos, self.respaldos, self.imagenes, self.salidas):
            p.mkdir(parents=True, exist_ok=True)
        return self


def resolver_rutas(datos: str | os.PathLike | None = None) -> Rutas:
    if datos:
        base = Path(datos)
    elif os.environ.get("TLAPALERO_DATOS"):
        base = Path(os.environ["TLAPALERO_DATOS"])
    else:
        base = RAIZ_APP / "data"
    return Rutas(base.expanduser().resolve())
