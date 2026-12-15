"""Biblioteca de fotos de productos.

Las fotos viven en subcarpetas por material (COBL, PVCS, GALV, ...). El nombre de cada archivo
termina con el código de subtipo de 2 caracteres (p. ej. ``PVCS03.png`` -> subtipo ``03``).

Se pueden usar varias carpetas raíz: las últimas tienen prioridad. Así la app lee las fotos
del prototipo (sin copiarlas) y las que agregue el usuario viven en su carpeta de datos.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
from pathlib import Path
from typing import Optional, Sequence

log = logging.getLogger(__name__)

EXTENSIONES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff")


class BibliotecaImagenes:
    def __init__(self, catalogo, raices: Sequence[Path | str], carpeta_propia: Optional[Path | str] = None):
        self.cat = catalogo
        self.raices = [Path(r) for r in raices]
        self.carpeta_propia = Path(carpeta_propia) if carpeta_propia else (self.raices[-1] if self.raices else None)
        self._por_material: Optional[dict[str, dict[str, dict]]] = None

    # -------------------------------------------------------------- escaneo
    def refrescar(self) -> None:
        self._por_material = None

    def _clave_material_de_carpeta(self, subcarpeta: str) -> Optional[str]:
        up = subcarpeta.upper()
        for _clave, nombre in self.cat.DIC_CATEGORIA_MOSTRAR.items():
            if nombre.upper().replace("-", " ").strip() == up:
                return nombre.upper()
        for clave, abrev in self.cat.DIC_CATEGORIA.items():
            if abrev.upper() == up:
                return self.cat.DIC_CATEGORIA_MOSTRAR.get(clave, "").upper()
        if "BRONCE" in up:
            return "BRONCE"
        if "ACERO INOX" in up or "INOX" in up:
            return "ACERO INOX"
        return None

    def escanear(self) -> dict[str, dict[str, dict]]:
        if self._por_material is not None:
            return self._por_material
        resultado: dict[str, dict[str, dict]] = {}
        for raiz in self.raices:
            if not raiz.is_dir():
                continue
            for sub in sorted(os.listdir(raiz)):
                ruta_sub = raiz / sub
                if not ruta_sub.is_dir() or sub.upper() == "AGREGADOS":
                    continue
                clave = self._clave_material_de_carpeta(sub)
                if not clave:
                    continue
                destino = resultado.setdefault(clave, {})
                for archivo in sorted(os.listdir(ruta_sub)):
                    base, ext = os.path.splitext(archivo)
                    if ext.lower() not in EXTENSIONES or len(base) < 2:
                        continue
                    subtipo = base[-2:]
                    if self.cat.es_subtipo_valido(subtipo):
                        destino[subtipo] = {"ruta": str(ruta_sub / archivo), "nombre": archivo, "subtipo": subtipo}
        self._por_material = resultado
        return resultado

    # -------------------------------------------------------------- consulta
    def obtener(self, material_codigo: str, subtipo_codigo: str) -> Optional[dict]:
        """Equivale a obtener_imagen_para_subtipo() del prototipo."""
        por_material = self.escanear()
        if not por_material:
            return None
        nombre = self.cat.DIC_CATEGORIA_MOSTRAR.get(material_codigo, "").upper()
        if nombre in por_material and subtipo_codigo in por_material[nombre]:
            return por_material[nombre][subtipo_codigo]
        especial = self.cat.obtener_nombre_material_especial(material_codigo, subtipo_codigo).upper()
        if especial in por_material and subtipo_codigo in por_material[especial]:
            return por_material[especial][subtipo_codigo]
        return None

    def buscar_agregada(self, material: str, nombre_imagen: str) -> Optional[str]:
        """Busca ``AGREGADOS/<material>/<nombre_imagen>*`` (la carpeta propia gana a las demás)."""
        for raiz in reversed(self.raices):
            sub = raiz / "AGREGADOS" / material
            if sub.is_dir():
                for archivo in sorted(os.listdir(sub)):
                    if archivo.startswith(nombre_imagen):
                        return str(sub / archivo)
        return None

    # ------------------------------------------------------------- escritura
    def carpeta_para_material(self, material_codigo: str) -> str:
        abrev = self.cat.DIC_CATEGORIA.get(material_codigo) or f"M{material_codigo}"
        return re.sub(r"[^A-Za-z0-9_-]", "_", abrev)

    def guardar_imagen(self, material_codigo: str, subtipo_codigo: str, origen: Path | str) -> Path:
        """Copia una foto a la carpeta propia con el nombre que el escáner espera."""
        if self.carpeta_propia is None:
            raise RuntimeError("No hay carpeta propia de imágenes configurada")
        origen = Path(origen)
        ext = origen.suffix.lower()
        if ext not in EXTENSIONES:
            raise ValueError(f"Formato de imagen no admitido: {ext}")
        if not self.cat.es_subtipo_valido(subtipo_codigo):
            raise ValueError(f"Subtipo no válido: {subtipo_codigo}")
        carpeta = self.carpeta_propia / self.carpeta_para_material(material_codigo)
        carpeta.mkdir(parents=True, exist_ok=True)
        # quitar versiones anteriores de la misma foto para que no haya ambigüedad
        for viejo in carpeta.glob(f"*{subtipo_codigo}.*"):
            if viejo.stem[-2:] == subtipo_codigo and viejo.suffix.lower() in EXTENSIONES:
                viejo.unlink()
        destino = carpeta / f"{self.carpeta_para_material(material_codigo)}{subtipo_codigo}{ext}"
        shutil.copy2(origen, destino)
        self.refrescar()
        return destino
