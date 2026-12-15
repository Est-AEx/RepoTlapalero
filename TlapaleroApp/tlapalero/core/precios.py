"""Operaciones de precios sobre el catálogo (equivale al menú de precios del prototipo).

Siempre se trabaja en dos pasos para evitar sorpresas: primero se PROPONE un cambio (lista de
códigos con precio actual y nuevo, sin tocar nada) y luego se APLICA. Cada aplicación queda en el
historial y se puede deshacer.
"""
from __future__ import annotations

from typing import Iterable, Optional


class ErrorPrecios(ValueError):
    pass


class ServicioPrecios:
    def __init__(self, app):
        self.app = app

    @property
    def cat(self):
        return self.app.catalogo

    @property
    def store(self):
        return self.app.precios

    # ---------------------------------------------------------------- consulta
    def codigos_alcance(self, material: Optional[str] = None, subtipo: Optional[str] = None,
                        medida: Optional[str] = None) -> list[str]:
        mats = [material.upper()] if material else None
        out = []
        for c in self.cat.todos_los_codigos(mats):
            if subtipo and c[1:3] != subtipo.upper():
                continue
            if medida and c[3] != medida.upper():
                continue
            out.append(c)
        return out

    def filas(self, material: Optional[str] = None, subtipo: Optional[str] = None, medida: Optional[str] = None,
              solo_sin_precio: bool = False, texto: str = "") -> list[dict]:
        codigos = self.codigos_alcance(material, subtipo, medida)
        precios = self.store.get_muchos(codigos)
        texto = texto.strip().upper()
        filas = []
        for c in codigos:
            p = precios[c]
            if solo_sin_precio and p > 0:
                continue
            nombre = self.cat.generar_clave_mostrar(c)
            if texto and texto not in c and texto not in nombre.upper():
                continue
            filas.append({"codigo": c, "nombre": nombre, "material": c[0], "subtipo": c[1:3],
                          "medida": self.cat.obtener_medida_legible(c[0], c[3]), "precio": p})
        return filas

    def sin_precio(self, materiales: Optional[Iterable[str]] = None) -> list[str]:
        codigos = list(self.cat.todos_los_codigos(materiales))
        precios = self.store.get_muchos(codigos)
        return [c for c in codigos if precios[c] <= 0]

    def resumen_por_material(self) -> list[dict]:
        out = []
        for m in self.cat.materiales():
            codigos = list(self.cat.todos_los_codigos([m]))
            if not codigos:
                continue
            precios = self.store.get_muchos(codigos)
            con = sum(1 for p in precios.values() if p > 0)
            out.append({"material": m, "nombre": self.cat.DIC_CATEGORIA_MOSTRAR.get(m, m),
                        "codigos": len(codigos), "con_precio": con, "sin_precio": len(codigos) - con})
        return out

    # --------------------------------------------------------------- propuestas
    def proponer_porcentaje(self, codigos: Iterable[str], porcentaje: float) -> list[dict]:
        """Sube/baja un porcentaje (negativo = baja). Solo afecta códigos que ya tienen precio."""
        if porcentaje <= -100:
            raise ErrorPrecios("El porcentaje no puede ser -100% o menor")
        factor = 1 + porcentaje / 100.0
        codigos = list(codigos)
        actuales = self.store.get_muchos(codigos)
        return [self._fila(c, actuales[c], round(actuales[c] * factor, 2)) for c in codigos if actuales[c] > 0]

    def proponer_precio_fijo(self, codigos: Iterable[str], precio: float) -> list[dict]:
        if precio < 0:
            raise ErrorPrecios("El precio no puede ser negativo")
        codigos = list(codigos)
        actuales = self.store.get_muchos(codigos)
        return [self._fila(c, actuales[c], round(precio, 2)) for c in codigos]

    def proponer_desde_diccionario(self, nuevos: dict[str, float]) -> list[dict]:
        for c in nuevos:
            if not self.cat.es_codigo_valido(c):
                raise ErrorPrecios(f"Código inválido: {c}")
        actuales = self.store.get_muchos(nuevos)
        return [self._fila(c, actuales[c], round(float(p), 2)) for c, p in nuevos.items()]

    def _fila(self, codigo: str, actual: float, nuevo: float) -> dict:
        return {"codigo": codigo, "nombre": self.cat.generar_clave_mostrar(codigo),
                "actual": actual, "nuevo": nuevo, "cambia": actual != nuevo}

    # ----------------------------------------------------------------- aplicar
    def aplicar(self, propuesta: Iterable[dict], origen: str = "manual") -> int:
        """Aplica una propuesta. Devuelve el id de lote (para deshacer) o 0 si no hubo cambios."""
        cambios = {f["codigo"]: f["nuevo"] for f in propuesta if f.get("cambia", True)}
        lote = self.store.set_muchos(cambios, origen)
        if lote:
            self.app._notificar("precios")
        return lote

    def establecer(self, codigo: str, precio: float, origen: str = "manual") -> int:
        codigo = codigo.strip().upper()
        if not self.cat.es_codigo_valido(codigo):
            raise ErrorPrecios(f"Código inválido: {codigo}")
        if precio < 0:
            raise ErrorPrecios("El precio no puede ser negativo")
        lote = self.store.set(codigo, precio, origen)
        if lote:
            self.app._notificar("precios")
        return lote

    def deshacer(self) -> int:
        n = self.store.deshacer_lote()
        if n:
            self.app._notificar("precios")
        return n

    # ------------------------------------------------------ importar / exportar
    def importar_csv(self, ruta) -> tuple[int, list[str]]:
        n, errores = self.store.importar_csv(ruta)
        if n:
            self.app._notificar("precios")
        return n, errores

    def exportar_csv(self, ruta) -> int:
        return self.store.exportar_csv(ruta)
