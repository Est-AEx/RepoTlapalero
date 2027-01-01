"""Preferencias de apariencia de ESTA computadora (tema, márgenes, tamaño de letra). No son datos del negocio.

Se guardan en ``preferencias.json`` dentro de la carpeta de datos; si el archivo se daña se usan los valores por defecto
(el archivo dañado no se borra). El nombre del programa NO va aquí: es del negocio y vive en «Datos del negocio».
"""
from __future__ import annotations

import json
import os
from pathlib import Path

TEMAS = ("claro", "oscuro", "medianoche", "ferreteria", "bosque", "contraste", "oceano", "atardecer", "arena")
TAM_LETRA = {"pequena": 12, "normal": 13, "grande": 15, "muy_grande": 17}
MARGEN_MIN, MARGEN_MAX = 6, 40
DEFECTO = {"tema": "claro", "margen": 18, "tam_letra": "normal", "sin_control_como_agotado": False}


class ErrorPreferencias(ValueError):
    pass


class Preferencias:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.datos = dict(DEFECTO)
        try:
            leido = json.loads(self.ruta.read_text(encoding="utf-8"))
            if isinstance(leido, dict):
                for k, v in leido.items():
                    if k in DEFECTO:
                        try:
                            self._validar(k, v)
                            self.datos[k] = v
                        except ErrorPreferencias:
                            pass                          # un valor raro no tira el resto
        except (OSError, ValueError):
            pass

    @staticmethod
    def _validar(clave: str, valor):
        if clave not in DEFECTO:
            raise ErrorPreferencias(f"Preferencia desconocida: {clave}")
        if clave == "tema" and valor not in TEMAS:
            raise ErrorPreferencias(f"Tema desconocido: {valor} (usa {', '.join(TEMAS)})")
        if clave == "tam_letra" and valor not in TAM_LETRA:
            raise ErrorPreferencias(f"Tamaño de letra desconocido: {valor} (usa {', '.join(TAM_LETRA)})")
        if clave == "margen" and not (isinstance(valor, int) and not isinstance(valor, bool) and MARGEN_MIN <= valor <= MARGEN_MAX):
            raise ErrorPreferencias(f"El margen va de {MARGEN_MIN} a {MARGEN_MAX} píxeles")
        if clave == "sin_control_como_agotado" and not isinstance(valor, bool):
            raise ErrorPreferencias("Debe ser sí o no")

    def get(self, clave: str):
        return self.datos[clave]

    def set(self, **cambios) -> None:
        for k, v in cambios.items():
            self._validar(k, v)
        self.datos.update(cambios)
        self.guardar()

    def restablecer(self) -> None:
        self.datos = dict(DEFECTO)
        self.guardar()

    def guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.datos, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.ruta)
