"""Gestión del catálogo: materiales, subtipos, medidas, restricciones, colores y demás configuración.

Equivale a todo el menú "Gestionar ..." del prototipo, pero sin ``input``/``print``: cada operación
valida, modifica la configuración dentro de ``app.modificar(...)`` (que guarda solo si todo salió bien)
y lanza ``ErrorGestion`` con un mensaje claro si algo no es válido.

Mejoras respecto al prototipo (para que lo que se crea realmente aparezca en los catálogos):
  * Al crear un material se inicializan también sus restricciones (medidas y subtipos).
  * Al eliminar un material/subtipo/medida se limpian todas las referencias, sin dejar restos.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

ALNUM = re.compile(r"^[0-9A-Z]$")
ALNUM2 = re.compile(r"^[0-9A-Z]{2}$")
CLAVES_COLOR = ("fondo", "texto", "texto_claro", "encabezado", "barra", "borde", "pie", "titulo",
                "subtitulo", "linea_separadora", "numero_pagina", "pie_pagina", "fondo_pagina")


class ErrorGestion(ValueError):
    """Operación no válida (mensaje pensado para mostrarse al usuario)."""


def _norm(texto: str) -> str:
    return (texto or "").strip().upper()


class Gestion:
    def __init__(self, app):
        self.app = app

    # atajos
    @property
    def c(self) -> dict[str, Any]:
        return self.app.config

    @property
    def cat(self):
        return self.app.catalogo

    def _asegurar(self, clave: str, tipo=dict):
        return self.c.setdefault(clave, tipo())

    # ================================================================ MATERIALES
    def listar_materiales(self) -> list[dict]:
        out = []
        for m in self.cat.materiales():
            out.append({
                "clave": m,
                "abreviatura": self.c.get("dic_categoria", {}).get(m, ""),
                "nombre": self.c.get("dic_categoria_mostrar", {}).get(m, ""),
                "titulo": self.c.get("titulos_pagina_personalizados", {}).get(m, ""),
                "sistema_medidas": self.cat.obtener_sistema_medidas(m),
                "n_medidas": len(self.c.get("restricciones_material", {}).get(m, [])),
                "n_subtipos": len(self.c.get("restricciones_material_subtipo", {}).get(m, [])),
                "n_codigos": sum(1 for _ in self.cat.todos_los_codigos([m])),
            })
        return out

    # El espacio de códigos está pre-asignado: 36 materiales (0-9, A-Z) y 1,296 subtipos (00-ZZ).
    # "Crear" significa tomar una casilla libre (o reutilizar una explícita).
    def es_material_libre(self, clave: str) -> bool:
        """Casilla sin usar: no existe, o conserva el nombre marcador de fábrica (p. ej. 'G_MATE')."""
        clave = _norm(clave)
        abrev = self.c.get("dic_categoria", {}).get(clave)
        return abrev is None or abrev == f"{clave}_MATE"

    def materiales_libres(self) -> list[str]:
        return [m for m in self.cat.MATERIALES_ORDEN if self.es_material_libre(m)]

    def siguiente_material_libre(self) -> Optional[str]:
        libres = self.materiales_libres()
        return libres[0] if libres else None

    def crear_material(self, abreviatura: str, nombre: str, titulo: Optional[str] = None,
                       clave: Optional[str] = None, sistema_medidas: Optional[str] = None,
                       medidas: Optional[Iterable[str]] = None, subtipos: Optional[Iterable[str]] = None,
                       sobrescribir: bool = False) -> str:
        """Crea un material en una casilla libre y devuelve su clave (1 carácter).

        Sin ``clave`` usa la primera casilla libre. Con ``clave`` solo se acepta una casilla libre, salvo
        ``sobrescribir=True`` (para reutilizar una en uso a propósito).
        """
        abreviatura, nombre = _norm(abreviatura), _norm(nombre)
        titulo = _norm(titulo) if titulo else nombre
        if clave is None:
            clave = self.siguiente_material_libre()
            if clave is None:
                raise ErrorGestion("No quedan claves de material libres (0-9, A-Z). "
                                   "Reutiliza o edita un material existente.")
        else:
            clave = _norm(clave)
            if not ALNUM.match(clave):
                raise ErrorGestion("La clave del material debe ser 1 carácter (0-9 o A-Z)")
            if not self.es_material_libre(clave) and not sobrescribir:
                en_uso = self.c["dic_categoria_mostrar"].get(clave, clave)
                raise ErrorGestion(f"La clave '{clave}' ya está en uso por '{en_uso}'")
        if not abreviatura or not nombre:
            raise ErrorGestion("Se requiere abreviatura y nombre")
        sistema = sistema_medidas or "normal"
        if sistema not in self.c.get("medidas", {}):
            raise ErrorGestion(f"El sistema de medidas '{sistema}' no existe")
        existentes = self.c["medidas"][sistema].get("numerico", {})
        medidas = [str(m).upper() for m in medidas] if medidas is not None else list(existentes.keys())
        for med in medidas:
            if med not in existentes:
                raise ErrorGestion(f"La medida '{med}' no existe en el sistema '{sistema}'")
        subtipos = [_norm(x) for x in (subtipos or [])]
        for x in subtipos:
            self._exige_subtipo(x)
        with self.app.modificar(f"crear material {clave}"):
            self._asegurar("dic_categoria")[clave] = abreviatura
            self._asegurar("dic_categoria_mostrar")[clave] = nombre
            self._asegurar("titulos_pagina_personalizados")[clave] = titulo
            self._asegurar("colores").setdefault("materiales", {})[clave] = _color_por_defecto(titulo)
            self._asegurar("restricciones_material")[clave] = medidas
            self._asegurar("restricciones_material_subtipo")[clave] = subtipos
            asign = self._asegurar("asignacion_medidas").setdefault("por_material", {})
            if sistema != "normal":
                asign[clave] = sistema
            else:
                asign.pop(clave, None)
        return clave

    def editar_material(self, clave: str, abreviatura: Optional[str] = None, nombre: Optional[str] = None,
                        titulo: Optional[str] = None) -> None:
        clave = _norm(clave)
        self._exige_material(clave)
        with self.app.modificar(f"editar material {clave}"):
            if abreviatura:
                self.c["dic_categoria"][clave] = _norm(abreviatura)
            if nombre:
                self.c["dic_categoria_mostrar"][clave] = _norm(nombre)
            if titulo:
                self._asegurar("titulos_pagina_personalizados")[clave] = _norm(titulo)
                mat = self.c.get("colores", {}).get("materiales", {}).get(clave)
                if mat is not None:
                    mat["nombre"] = _norm(titulo)

    def eliminar_material(self, clave: str) -> dict:
        """Elimina el material y todas sus referencias. Devuelve qué se quitó."""
        clave = _norm(clave)
        self._exige_material(clave)
        quitado: dict[str, int] = {}
        with self.app.modificar(f"eliminar material {clave}"):
            for k in ("dic_categoria", "dic_categoria_mostrar", "titulos_pagina_personalizados",
                      "restricciones_material", "restricciones_material_subtipo"):
                self.c.get(k, {}).pop(clave, None)
            self.c.get("colores", {}).get("materiales", {}).pop(clave, None)
            self.c.get("asignacion_medidas", {}).get("por_material", {}).pop(clave, None)
            agregados = self.c.get("codigos_agregados", [])
            nuevos = [a for a in agregados if a.get("material") != clave]
            quitado["codigos_agregados"] = len(agregados) - len(nuevos)
            if "codigos_agregados" in self.c:
                self.c["codigos_agregados"] = nuevos
            evitar = self.c.get("codigos_a_evitar", [])
            nuevos_e = [e for e in evitar if not e.startswith(clave)]
            quitado["codigos_a_evitar"] = len(evitar) - len(nuevos_e)
            if "codigos_a_evitar" in self.c:
                self.c["codigos_a_evitar"] = nuevos_e
        return quitado

    def _exige_material(self, clave: str) -> None:
        if clave not in self.c.get("dic_categoria", {}):
            raise ErrorGestion(f"El material '{clave}' no existe")

    # ================================================================== SUBTIPOS
    def listar_subtipos(self) -> list[dict]:
        out = []
        usados: dict[str, list[str]] = {}
        for mat, subs in self.c.get("restricciones_material_subtipo", {}).items():
            for s in subs:
                usados.setdefault(s, []).append(mat)
        for clave in sorted(self.c.get("dic_subcategoria", {})):
            out.append({
                "clave": clave,
                "abreviatura": self.c["dic_subcategoria"].get(clave, ""),
                "nombre": self.c.get("dic_subcategoria_mostrar", {}).get(clave, ""),
                "medidas": list(self.c.get("restricciones_subtipo", {}).get(clave, [])),
                "materiales": sorted(usados.get(clave, [])),
            })
        return out

    def es_subtipo_libre(self, clave: str, solo_en_blanco: bool = False) -> bool:
        """Casilla sin usar: no está asignada a ningún material y no tiene medidas.

        Con ``solo_en_blanco`` exige además el nombre vacío de fábrica ('-----'), para no pisar
        casillas que ya traen un nombre preparado (p. ej. 'P. L. ROJA').
        """
        clave = _norm(clave)
        if clave not in self.c.get("dic_subcategoria", {}):
            return True
        if self.c.get("restricciones_subtipo", {}).get(clave):
            return False
        if any(clave in subs for subs in self.c.get("restricciones_material_subtipo", {}).values()):
            return False
        if solo_en_blanco:
            return self.c["dic_subcategoria"].get(clave, "-----").strip("-") == ""
        return True

    def subtipos_libres(self, solo_en_blanco: bool = True) -> list[str]:
        alfa = self.cat.MATERIALES_ORDEN
        return [a + b for a in alfa for b in alfa if self.es_subtipo_libre(a + b, solo_en_blanco)]

    def siguiente_subtipo_libre(self) -> Optional[str]:
        libres = self.subtipos_libres(solo_en_blanco=True)
        return libres[0] if libres else None

    def crear_subtipo(self, abreviatura: str, nombre: str, clave: Optional[str] = None,
                      medidas: Optional[Iterable[str]] = None, materiales: Optional[Iterable[str]] = None,
                      sobrescribir: bool = False) -> str:
        """Crea un subtipo (producto) en una casilla libre y devuelve su clave (2 caracteres)."""
        abreviatura, nombre = _norm(abreviatura), _norm(nombre)
        if clave is None:
            clave = self.siguiente_subtipo_libre()
            if clave is None:
                raise ErrorGestion("No quedan casillas de subtipo en blanco. Reutiliza o edita un subtipo existente.")
        else:
            clave = _norm(clave)
            if not ALNUM2.match(clave):
                raise ErrorGestion("La clave del subtipo debe ser de 2 caracteres (0-9 o A-Z)")
            if not self.es_subtipo_libre(clave) and not sobrescribir:
                en_uso = self.c["dic_subcategoria_mostrar"].get(clave, clave)
                raise ErrorGestion(f"La clave '{clave}' ya está en uso por '{en_uso}'")
            if (self.es_subtipo_libre(clave) and not self.es_subtipo_libre(clave, solo_en_blanco=True)
                    and not sobrescribir):
                previo = self.c["dic_subcategoria_mostrar"].get(clave, clave)
                raise ErrorGestion(f"La casilla '{clave}' ya trae el nombre '{previo}'. "
                                   "Confirma que quieres reemplazarlo.")
        if not abreviatura or not nombre:
            raise ErrorGestion("Se requiere abreviatura y nombre")
        materiales = [_norm(m) for m in (materiales or [])]
        for m in materiales:
            self._exige_material(m)
        with self.app.modificar(f"crear subtipo {clave}"):
            self._asegurar("dic_subcategoria")[clave] = abreviatura
            self._asegurar("dic_subcategoria_mostrar")[clave] = nombre
            self._asegurar("restricciones_subtipo")[clave] = [str(m).upper() for m in (medidas or [])]
            for m in materiales:
                lista = self._asegurar("restricciones_material_subtipo").setdefault(m, [])
                if clave not in lista:
                    lista.append(clave)
        return clave

    def editar_subtipo(self, clave: str, abreviatura: Optional[str] = None, nombre: Optional[str] = None) -> None:
        clave = _norm(clave)
        self._exige_subtipo(clave)
        with self.app.modificar(f"editar subtipo {clave}"):
            if abreviatura:
                self.c["dic_subcategoria"][clave] = _norm(abreviatura)
            if nombre:
                self._asegurar("dic_subcategoria_mostrar")[clave] = _norm(nombre)

    def eliminar_subtipo(self, clave: str) -> dict:
        clave = _norm(clave)
        self._exige_subtipo(clave)
        quitado = {"materiales": 0, "codigos_agregados_huerfanos": 0}
        with self.app.modificar(f"eliminar subtipo {clave}"):
            for k in ("dic_subcategoria", "dic_subcategoria_mostrar", "restricciones_subtipo",
                      "config_especial_por_subtipo", "texto_en_imagen"):
                self.c.get(k, {}).pop(clave, None)
            for mat, lista in self.c.get("restricciones_material_subtipo", {}).items():
                if clave in lista:
                    lista.remove(clave)
                    quitado["materiales"] += 1
            for k in ("orden_subtipos_personalizado", "subtipos_con_numero"):
                if clave in self.c.get(k, []):
                    self.c[k].remove(clave)
            quitado["codigos_agregados_huerfanos"] = sum(
                1 for a in self.c.get("codigos_agregados", []) if a.get("subtipo_despues") == clave)
        return quitado

    def asignar_subtipo_a_material(self, material: str, subtipo: str, activo: bool = True) -> None:
        material, subtipo = _norm(material), _norm(subtipo)
        self._exige_material(material)
        self._exige_subtipo(subtipo)
        with self.app.modificar(f"{'asignar' if activo else 'quitar'} subtipo {subtipo} a {material}"):
            lista = self._asegurar("restricciones_material_subtipo").setdefault(material, [])
            if activo and subtipo not in lista:
                lista.append(subtipo)
            elif not activo and subtipo in lista:
                lista.remove(subtipo)

    def set_orden_subtipos(self, orden: Iterable[str]) -> None:
        orden = [_norm(s) for s in orden]
        for s in orden:
            self._exige_subtipo(s)
        with self.app.modificar("orden de subtipos"):
            self.c["orden_subtipos_personalizado"] = orden

    def set_subtipos_con_numero(self, subtipos: Iterable[str]) -> None:
        subtipos = [_norm(s) for s in subtipos]
        for s in subtipos:
            self._exige_subtipo(s)
        with self.app.modificar("subtipos con número"):
            self.c["subtipos_con_numero"] = subtipos

    def _exige_subtipo(self, clave: str) -> None:
        if clave not in self.c.get("dic_subcategoria", {}):
            raise ErrorGestion(f"El subtipo '{clave}' no existe")

    # ================================================================== MEDIDAS
    def listar_sistemas_medidas(self) -> dict[str, dict]:
        asign = self.c.get("asignacion_medidas", {}).get("por_material", {})
        out = {}
        for nombre, sis in self.c.get("medidas", {}).items():
            out[nombre] = {
                "medidas": {k: (sis.get("numerico", {}).get(k, ""), sis.get("mostrar", {}).get(k, ""))
                            for k in sis.get("numerico", {})},
                "materiales": sorted(m for m, s in asign.items() if s == nombre),
            }
        return out

    def crear_sistema_medidas(self, nombre: str, medidas: Optional[dict[str, tuple[str, str]]] = None) -> None:
        nombre = nombre.strip().lower()
        if not nombre:
            raise ErrorGestion("Se requiere un nombre")
        if nombre in self.c.get("medidas", {}):
            raise ErrorGestion(f"El sistema '{nombre}' ya existe")
        with self.app.modificar(f"crear sistema de medidas {nombre}"):
            sis = self._asegurar("medidas").setdefault(nombre, {"numerico": {}, "mostrar": {}})
            for clave, (num, mostrar) in (medidas or {}).items():
                sis["numerico"][str(clave)] = num
                sis["mostrar"][str(clave)] = mostrar

    def set_medida(self, sistema: str, clave: str, numerico: str, mostrar: str) -> None:
        """Agrega o edita una medida de un sistema."""
        clave = _norm(clave)
        if sistema not in self.c.get("medidas", {}):
            raise ErrorGestion(f"El sistema '{sistema}' no existe")
        if len(clave) != 1:
            raise ErrorGestion("La clave de medida debe ser 1 carácter")
        with self.app.modificar(f"medida {clave} en {sistema}"):
            sis = self.c["medidas"][sistema]
            sis.setdefault("numerico", {})[clave] = numerico
            sis.setdefault("mostrar", {})[clave] = mostrar

    def eliminar_medida(self, sistema: str, clave: str) -> None:
        clave = _norm(clave)
        if clave not in self.c.get("medidas", {}).get(sistema, {}).get("numerico", {}):
            raise ErrorGestion(f"La medida '{clave}' no existe en '{sistema}'")
        with self.app.modificar(f"eliminar medida {clave} de {sistema}"):
            sis = self.c["medidas"][sistema]
            sis["numerico"].pop(clave, None)
            sis.get("mostrar", {}).pop(clave, None)
            for mat in self.cat.materiales():
                if self.cat.obtener_sistema_medidas(mat) == sistema:
                    lista = self.c.get("restricciones_material", {}).get(mat, [])
                    if clave in lista:
                        lista.remove(clave)

    def eliminar_sistema_medidas(self, nombre: str) -> None:
        if nombre == "normal":
            raise ErrorGestion("El sistema 'normal' es el predeterminado y no se puede eliminar")
        if nombre not in self.c.get("medidas", {}):
            raise ErrorGestion(f"El sistema '{nombre}' no existe")
        with self.app.modificar(f"eliminar sistema de medidas {nombre}"):
            del self.c["medidas"][nombre]
            asign = self.c.get("asignacion_medidas", {}).get("por_material", {})
            for m in [m for m, s in asign.items() if s == nombre]:
                del asign[m]

    def asignar_sistema_a_material(self, material: str, sistema: Optional[str]) -> None:
        """Asigna un sistema a un material (None = volver al predeterminado)."""
        material = _norm(material)
        self._exige_material(material)
        if sistema and sistema not in self.c.get("medidas", {}):
            raise ErrorGestion(f"El sistema '{sistema}' no existe")
        with self.app.modificar(f"sistema de medidas de {material}"):
            asign = self._asegurar("asignacion_medidas").setdefault("por_material", {})
            if sistema and sistema != "normal":
                asign[material] = sistema
            else:
                asign.pop(material, None)

    # ============================================================== RESTRICCIONES
    def set_medidas_material(self, material: str, medidas: Iterable[str]) -> None:
        material = _norm(material)
        self._exige_material(material)
        medidas = [str(m).upper() for m in medidas]
        sistema = self.cat.obtener_sistema_medidas(material)
        existentes = self.c.get("medidas", {}).get(sistema, {}).get("numerico", {})
        malas = [m for m in medidas if m not in existentes]
        if malas:
            raise ErrorGestion(f"Medidas inexistentes en el sistema '{sistema}': {', '.join(malas)}")
        with self.app.modificar(f"medidas permitidas de {material}"):
            self._asegurar("restricciones_material")[material] = medidas

    def set_medidas_subtipo(self, subtipo: str, medidas: Iterable[str]) -> None:
        subtipo = _norm(subtipo)
        self._exige_subtipo(subtipo)
        with self.app.modificar(f"medidas permitidas del subtipo {subtipo}"):
            self._asegurar("restricciones_subtipo")[subtipo] = [str(m).upper() for m in medidas]

    def set_subtipos_material(self, material: str, subtipos: Iterable[str]) -> None:
        material = _norm(material)
        self._exige_material(material)
        subtipos = [_norm(s) for s in subtipos]
        for s in subtipos:
            self._exige_subtipo(s)
        with self.app.modificar(f"subtipos de {material}"):
            self._asegurar("restricciones_material_subtipo")[material] = subtipos

    # ================================================================== COLORES
    def get_colores(self, material: str) -> dict:
        return dict(self.c.get("colores", {}).get("materiales", {}).get(_norm(material), {}))

    def set_color(self, material: str, clave: str, rgb: Iterable[float]) -> None:
        material = _norm(material)
        self._exige_material(material)
        if clave not in CLAVES_COLOR:
            raise ErrorGestion(f"Elemento de color desconocido: {clave}")
        rgb = [round(float(x), 4) for x in rgb]
        if len(rgb) != 3 or any(not 0 <= x <= 1 for x in rgb):
            raise ErrorGestion("El color debe ser 3 valores entre 0 y 1 (R, G, B)")
        with self.app.modificar(f"color {clave} de {material}"):
            mats = self._asegurar("colores").setdefault("materiales", {})
            mats.setdefault(material, _color_por_defecto(self.cat.DIC_CATEGORIA_MOSTRAR.get(material, material)))[clave] = rgb

    def copiar_colores(self, origen: str, destino: str) -> None:
        import copy
        origen, destino = _norm(origen), _norm(destino)
        self._exige_material(destino)
        col = self.c.get("colores", {}).get("materiales", {})
        if origen not in col:
            raise ErrorGestion(f"El material '{origen}' no tiene colores definidos")
        with self.app.modificar(f"copiar colores {origen}->{destino}"):
            nuevo = copy.deepcopy(col[origen])
            nuevo["nombre"] = col.get(destino, {}).get("nombre", self.cat.DIC_CATEGORIA_MOSTRAR.get(destino, destino))
            col[destino] = nuevo

    def restablecer_colores(self, material: str) -> None:
        material = _norm(material)
        self._exige_material(material)
        with self.app.modificar(f"restablecer colores de {material}"):
            self._asegurar("colores").setdefault("materiales", {})[material] = _color_por_defecto(
                self.cat.DIC_CATEGORIA_MOSTRAR.get(material, material))

    # ========================================================= CONFIG ESPECIAL
    def set_config_especial(self, subtipo: str, material_nombre: str, prefijo_clave: str,
                            nombre_subcategoria: str = "") -> None:
        subtipo = _norm(subtipo)
        self._exige_subtipo(subtipo)
        with self.app.modificar(f"config especial {subtipo}"):
            self._asegurar("config_especial_por_subtipo")[subtipo] = {
                "material_nombre": material_nombre, "prefijo_clave": prefijo_clave,
                "nombre_subcategoria": nombre_subcategoria}

    def eliminar_config_especial(self, subtipo: str) -> None:
        subtipo = _norm(subtipo)
        if subtipo not in self.c.get("config_especial_por_subtipo", {}):
            raise ErrorGestion(f"No hay configuración especial para '{subtipo}'")
        with self.app.modificar(f"quitar config especial {subtipo}"):
            del self.c["config_especial_por_subtipo"][subtipo]

    # =========================================================== CÓDIGOS AGREGADOS
    CAMPOS_AGREGADO = ("material", "subtipo_despues", "codigo_barras_venta", "descripcion", "nombre_imagen")

    def agregar_codigo_agregado(self, **datos) -> int:
        item = self._validar_agregado(datos)
        with self.app.modificar("agregar código especial"):
            self._asegurar("codigos_agregados", list).append(item)
            return len(self.c["codigos_agregados"]) - 1

    def editar_codigo_agregado(self, indice: int, **cambios) -> None:
        lista = self.c.get("codigos_agregados", [])
        if not 0 <= indice < len(lista):
            raise ErrorGestion("Índice de código especial fuera de rango")
        item = self._validar_agregado({**lista[indice], **cambios})
        with self.app.modificar("editar código especial"):
            lista[indice] = item

    def eliminar_codigo_agregado(self, indice: int) -> None:
        lista = self.c.get("codigos_agregados", [])
        if not 0 <= indice < len(lista):
            raise ErrorGestion("Índice de código especial fuera de rango")
        with self.app.modificar("eliminar código especial"):
            del lista[indice]

    def _validar_agregado(self, datos: dict) -> dict:
        item = dict(datos)
        item["material"] = _norm(item.get("material", ""))
        item["subtipo_despues"] = _norm(item.get("subtipo_despues", ""))
        self._exige_material(item["material"])
        if item["subtipo_despues"]:
            self._exige_subtipo(item["subtipo_despues"])
        if not str(item.get("codigo_barras_venta", "")).strip():
            raise ErrorGestion("Se requiere el código de barras de venta")
        item["codigo_barras_venta"] = str(item["codigo_barras_venta"]).strip()
        return item

    # ================================================================= EVITAR
    def evitar_codigo(self, codigo: str) -> None:
        codigo = _norm(codigo)
        if len(codigo) != 4:
            raise ErrorGestion("El código debe tener 4 caracteres")
        with self.app.modificar(f"evitar {codigo}"):
            lista = self._asegurar("codigos_a_evitar", list)
            if codigo not in lista:
                lista.append(codigo)
                lista.sort()

    def permitir_codigo(self, codigo: str) -> None:
        codigo = _norm(codigo)
        if codigo not in self.c.get("codigos_a_evitar", []):
            raise ErrorGestion(f"El código '{codigo}' no está en la lista de evitados")
        with self.app.modificar(f"permitir {codigo}"):
            self.c["codigos_a_evitar"].remove(codigo)

    # ================================================================ GENERAL
    def set_prefijo(self, prefijo: str) -> None:
        prefijo = prefijo.strip()
        if not prefijo or not prefijo.isdigit():
            raise ErrorGestion("El prefijo debe ser numérico (por ejemplo 2026)")
        with self.app.modificar("prefijo del código numérico"):
            self.c["prefijo_codigo_numerico"] = prefijo

    def set_dimensiones(self, columnas: Optional[int] = None, filas: Optional[int] = None) -> None:
        for nombre, v in (("columnas", columnas), ("filas", filas)):
            if v is not None and not 1 <= int(v) <= 12:
                raise ErrorGestion(f"{nombre.capitalize()} debe estar entre 1 y 12")
        with self.app.modificar("dimensiones de página"):
            if columnas is not None:
                self.c["codigos_por_fila"] = int(columnas)
            if filas is not None:
                self.c["codigos_por_columna"] = int(filas)

    def set_margenes(self, izquierdo=None, superior=None, derecho=None, inferior=None) -> None:
        valores = dict(margen_izquierdo=izquierdo, margen_superior=superior,
                       margen_derecho=derecho, margen_inferior=inferior)
        for k, v in valores.items():
            if v is not None and not 0 <= float(v) <= 200:
                raise ErrorGestion(f"{k} debe estar entre 0 y 200")
        with self.app.modificar("márgenes"):
            for k, v in valores.items():
                if v is not None:
                    self.c[k] = float(v) if not float(v).is_integer() else int(v)

    # ================================================================ RESUMEN
    def resumen(self) -> dict:
        c = self.c
        return {
            "materiales": len(c.get("dic_categoria", {})),
            "subtipos": len(c.get("dic_subcategoria", {})),
            "sistemas_medidas": {k: len(v.get("numerico", {})) for k, v in c.get("medidas", {}).items()},
            "codigos_validos": sum(1 for _ in self.cat.todos_los_codigos()),
            "codigos_a_evitar": len(c.get("codigos_a_evitar", [])),
            "codigos_agregados": len(c.get("codigos_agregados", [])),
            "config_especial": len(c.get("config_especial_por_subtipo", {})),
            "prefijo": c.get("prefijo_codigo_numerico", "2026"),
            "pagina": f"{c.get('codigos_por_fila', 3)} x {c.get('codigos_por_columna', 6)}",
            "precios_capturados": self.app.precios.contar(),
        }


def _color_por_defecto(nombre: str) -> dict:
    import copy
    from .catalogo import _COLOR_DEFAULT
    d = copy.deepcopy(_COLOR_DEFAULT)
    d["nombre"] = nombre
    return d
