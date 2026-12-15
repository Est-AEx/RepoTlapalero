"""Base común de los generadores de PDF (catálogo, simplificado, lista de precios).

La clase base solo prepara geometría de página y datos compartidos; el dibujo de cada formato
está en su propio módulo. No imprime ni pide datos: informa por ``al_log`` y ``al_progreso`` y
puede cancelarse con ``cancelado()`` (útil para un botón "Cancelar" en la GUI).
"""
from __future__ import annotations

import logging
import os
from typing import Callable, Optional

from reportlab.lib.pagesizes import letter

log = logging.getLogger(__name__)


class Cancelado(Exception):
    """El usuario canceló la generación."""


class GeneradorBase:
    def __init__(self, catalogo, barcodes, imagenes, archivo_salida: str, *,
                 columnas: int, filas: int, mostrar_precios: bool = True,
                 al_log: Optional[Callable[[str], None]] = None,
                 al_progreso: Optional[Callable[[int, int], None]] = None,
                 cancelado: Optional[Callable[[], bool]] = None):
        self.cat = catalogo
        self.bc = barcodes
        self.imgs = imagenes
        self.archivo_salida = str(archivo_salida)
        self.mostrar_precios = mostrar_precios
        self._al_log = al_log
        self._al_progreso = al_progreso
        self._cancelado = cancelado

        self.tamano_pagina = letter
        self.ancho_pagina, self.alto_pagina = self.tamano_pagina
        self.margen_izquierdo = self.cat.MARGEN_IZQUIERDO
        self.margen_superior = self.cat.MARGEN_SUPERIOR
        self.margen_derecho = self.cat.MARGEN_DERECHO
        self.margen_inferior = self.cat.MARGEN_INFERIOR
        self.codigos_por_fila = columnas
        self.codigos_por_columna = filas

        ancho_util = self.ancho_pagina - self.margen_izquierdo - self.margen_derecho
        alto_util = self.alto_pagina - self.margen_superior - self.margen_inferior
        self.ancho_celda = ancho_util / self.codigos_por_fila
        self.alto_celda = alto_util / self.codigos_por_columna
        self.ancho_codigo = self.ancho_celda * 0.92
        self.alto_codigo = self.alto_celda * 0.34

        self.codigos_agregados_ordenados = sorted(
            self.cat.CODIGOS_AGREGADOS,
            key=lambda x: (x.get("material", ""), x.get("subtipo_despues", ""), x.get("codigo_barras_venta", "")))
        self.codigos_agregados_por_subtipo: dict[str, list] = {}
        self.codigos_agregados_por_material_subtipo: dict[tuple, list] = {}
        for item in self.codigos_agregados_ordenados:
            subtipo = item.get("subtipo_despues", "")
            self.codigos_agregados_por_subtipo.setdefault(subtipo, []).append(item)
            self.codigos_agregados_por_material_subtipo.setdefault((item.get("material", ""), subtipo), []).append(item)

    # ------------------------------------------------------------ ganchos
    def _log(self, mensaje: str) -> None:
        log.info(mensaje)
        if self._al_log:
            self._al_log(mensaje)

    def _progreso(self, hechos: int, total: int) -> None:
        if self._al_progreso:
            self._al_progreso(hechos, total)

    def _verificar_cancelado(self) -> None:
        if self._cancelado and self._cancelado():
            raise Cancelado()

    # --------------------------------------------------------- uso público
    def generar(self, codigos: list[str]) -> bool:
        """Genera el PDF. Escribe a un temporal y lo mueve al destino solo si terminó bien."""
        final = self.archivo_salida
        os.makedirs(os.path.dirname(os.path.abspath(final)) or ".", exist_ok=True)
        temporal = final + ".parcial"
        self.archivo_salida = temporal
        try:
            ok = self.generar_pdf(codigos)
            if ok:
                os.replace(temporal, final)
            return ok
        finally:
            self.archivo_salida = final
            self.bc.limpiar_temp_files()
            if os.path.exists(temporal):
                try:
                    os.unlink(temporal)
                except OSError:
                    pass

    def generar_pdf(self, codigos: list[str]) -> bool:  # lo implementa cada formato
        raise NotImplementedError
