"""Dominio del catálogo: códigos, nombres, medidas, colores y validación.

Esta capa NO imprime, NO pide datos por teclado y NO conoce la interfaz (consola o GUI).
Trabaja sobre un diccionario de configuración (``config``) y un almacén de precios; como
las constantes se calculan en cada acceso (propiedades), cualquier cambio a ``config``
se refleja de inmediato sin tener que reiniciar nada.

Las funciones de nombres/colores/validación provienen del prototipo (BarCodeProyect/catfast.py),
convertidas de funciones globales a métodos para poder usar más de un catálogo a la vez
y para que las pruebas no dependan de archivos en disco.
"""
from __future__ import annotations

from typing import Any, Iterable, Iterator, Optional, Protocol

MATERIALES_ORDEN_BASE = list("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")

_COLOR_DEFAULT = {
    "nombre": "MATERIAL DEFAULT",
    "fondo": [0.98, 0.98, 0.98],
    "texto": [0.2, 0.2, 0.2],
    "texto_claro": [0.3, 0.3, 0.3],
    "encabezado": [0.0, 0.0, 0.5],
    "barra": [0.6, 0.6, 0.8],
    "borde": [0.7, 0.7, 0.7],
    "pie": [0.4, 0.4, 0.4],
    "titulo": [0.0, 0.0, 0.188],
    "subtitulo": [0.2, 0.2, 0.5],
    "linea_separadora": [0.6, 0.6, 0.8],
    "numero_pagina": [0.3, 0.3, 0.3],
    "pie_pagina": [0.4, 0.4, 0.4],
    "fondo_pagina": [0.98, 0.98, 0.98],
}


class ProveedorPrecios(Protocol):
    def get(self, codigo: str) -> float: ...


class Catalogo:
    def __init__(self, config: dict[str, Any], precios: ProveedorPrecios):
        self.config = config
        self.precios = precios

    # ------------------------------------------------------------ constantes
    @property
    def MATERIALES_ORDEN(self) -> list[str]:
        return MATERIALES_ORDEN_BASE

    @property
    def COLOR_DEFAULT(self) -> dict[str, Any]:
        return _COLOR_DEFAULT

    # Propiedades que leen directamente de la configuración (nombres iguales a los del prototipo).
    @property
    def CODIGOS_A_EVITAR(self):
        return self.config.get('codigos_a_evitar', [])

    @property
    def PREFIJO_CODIGO_NUMERICO(self):
        return self.config.get('prefijo_codigo_numerico', '2026')

    @property
    def ORDEN_SUBTIPOS_PERSONALIZADO(self):
        return self.config.get('orden_subtipos_personalizado', [])

    @property
    def SUBTIPOS_CON_NUMERO(self):
        return self.config.get('subtipos_con_numero', [])

    @property
    def TEXTO_EN_IMAGEN(self):
        return self.config.get('texto_en_imagen', {})

    @property
    def DIC_CATEGORIA(self):
        return self.config.get('dic_categoria', {})

    @property
    def DIC_CATEGORIA_MOSTRAR(self):
        return self.config.get('dic_categoria_mostrar', {})

    @property
    def TITULOS_PAGINA_PERSONALIZADOS(self):
        return self.config.get('titulos_pagina_personalizados', {})

    @property
    def DIC_SUBCATEGORIA(self):
        return self.config.get('dic_subcategoria', {})

    @property
    def DIC_SUBCATEGORIA_MOSTRAR(self):
        return self.config.get('dic_subcategoria_mostrar', {})

    @property
    def RESTRICCIONES_MATERIAL(self):
        return self.config.get('restricciones_material', {})

    @property
    def RESTRICCIONES_SUBTIPO(self):
        return self.config.get('restricciones_subtipo', {})

    @property
    def RESTRICCIONES_MATERIAL_SUBTIPO(self):
        return self.config.get('restricciones_material_subtipo', {})

    @property
    def CONFIG_ESPECIAL_POR_SUBTIPO(self):
        return self.config.get('config_especial_por_subtipo', {})

    @property
    def CODIGOS_AGREGADOS(self):
        return self.config.get('codigos_agregados', [])

    @property
    def MEDIDAS(self):
        return self.config.get('medidas', {})

    @property
    def ASIGNACION_MEDIDAS(self):
        return self.config.get('asignacion_medidas', {})

    @property
    def COLORES_MATERIALES(self):
        return self.config.get('colores', {}).get('materiales', {})

    @property
    def COLORES_ESPECIALES(self):
        return self.config.get('colores', {}).get('especiales', {})

    @property
    def FUENTES(self):
        return self.config.get('fuentes', {})

    @property
    def ESPACIOS(self):
        return self.config.get('espacios', {})

    @property
    def CONFIG_BARCODE(self):
        return self.config.get('config_barcode', {})

    @property
    def CONFIG_BARCODE_SUBTIPO(self):
        return self.config.get('config_barcode_subtipo', {})

    @property
    def CODIGOS_POR_FILA(self):
        return self.config.get('codigos_por_fila', 3)

    @property
    def CODIGOS_POR_COLUMNA(self):
        return self.config.get('codigos_por_columna', 6)

    @property
    def MARGEN_IZQUIERDO(self):
        return self.config.get('margen_izquierdo', 10)

    @property
    def MARGEN_SUPERIOR(self):
        return self.config.get('margen_superior', 65)

    @property
    def MARGEN_DERECHO(self):
        return self.config.get('margen_derecho', 10)

    @property
    def MARGEN_INFERIOR(self):
        return self.config.get('margen_inferior', 30)

    # -------------------------------------------------------------- precios
    def obtener_precio(self, codigo: str) -> float:
        return self.precios.get(codigo)

    # ------------------------------------------------- funciones del prototipo
    def es_subtipo_valido(self, cadena):
        if len(cadena) != 2:
            return False
        return all(c.upper() in '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ' for c in cadena)

    def es_hexadecimal_valido(self, cadena):
        if not cadena:
            return False
        if len(cadena) == 1:
            return cadena.upper() in '0123456789ABCDEF'
        try:
            int(cadena, 16)
            return True
        except ValueError:
            return False

    def es_material_valido(self, caracter):
        return caracter.upper() in '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'

    def es_codigo_valido(self, codigo):
        if len(codigo) != 4:
            return False
        if not self.es_material_valido(codigo[0]):
            return False
        if not self.es_subtipo_valido(codigo[1:3]):
            return False
        if not self.es_hexadecimal_valido(codigo[3]):
            return False
        return True

    def obtener_sistema_medidas(self, material_codigo):
        por_material = self.ASIGNACION_MEDIDAS.get('por_material', {})
        if material_codigo in por_material:
            return por_material[material_codigo]
        return "normal"

    def obtener_medida_numerica(self, material_codigo, medida_codigo):
        sistema = self.obtener_sistema_medidas(material_codigo)
        medidas_sistema = self.MEDIDAS.get(sistema, {}).get('numerico', {})
        return medidas_sistema.get(medida_codigo, f"M{medida_codigo}")

    def obtener_medida_legible(self, material_codigo, medida_codigo):
        sistema = self.obtener_sistema_medidas(material_codigo)
        medidas_sistema = self.MEDIDAS.get(sistema, {}).get('mostrar', {})
        return medidas_sistema.get(medida_codigo, f"M{medida_codigo}")

    def obtener_colores_material(self, material_codigo, subtipo_codigo=None):
        if subtipo_codigo:
            config_especial = self.CONFIG_ESPECIAL_POR_SUBTIPO.get(subtipo_codigo, {})
            if config_especial.get('es_config_especial', False):
                nombre_material = config_especial.get('nombre_material', '').upper()
                if nombre_material in self.COLORES_ESPECIALES:
                    return self.COLORES_ESPECIALES[nombre_material]
    
        if material_codigo in self.COLORES_MATERIALES:
            return self.COLORES_MATERIALES[material_codigo]
        return self.COLOR_DEFAULT

    def obtener_color(self, codigo_material, clave_color, subtipo_codigo=None):
        colores = self.obtener_colores_material(codigo_material, subtipo_codigo)
        return colores.get(clave_color, self.COLOR_DEFAULT.get(clave_color, [0.5, 0.5, 0.5]))

    def obtener_fondo_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'fondo', subtipo_codigo)

    def obtener_texto_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'texto', subtipo_codigo)

    def obtener_texto_claro_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'texto_claro', subtipo_codigo)

    def obtener_encabezado_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'encabezado', subtipo_codigo)

    def obtener_barra_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'barra', subtipo_codigo)

    def obtener_borde_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'borde', subtipo_codigo)

    def obtener_pie_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'pie', subtipo_codigo)

    def obtener_titulo_material(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'titulo', subtipo_codigo)

    def obtener_fondo_pagina(self, codigo_material, subtipo_codigo=None):
        return self.obtener_color(codigo_material, 'fondo_pagina', subtipo_codigo)

    def obtener_nombre_material_desde_json(self, material_codigo, subtipo_codigo=None):
        if subtipo_codigo:
            config_especial = self.CONFIG_ESPECIAL_POR_SUBTIPO.get(subtipo_codigo, {})
            if config_especial.get('es_config_especial', False):
                nombre = config_especial.get('nombre_material', '')
                if nombre:
                    return nombre.upper()
    
        colores = self.obtener_colores_material(material_codigo)
        return colores.get('nombre', self.DIC_CATEGORIA_MOSTRAR.get(material_codigo, f"MATERIAL-{material_codigo}"))

    def obtener_titulo_pagina(self, material_codigo):
        return self.TITULOS_PAGINA_PERSONALIZADOS.get(material_codigo, 
                    self.DIC_CATEGORIA_MOSTRAR.get(material_codigo, f"Material-{material_codigo}"))

    def obtener_config_especial(self, material_codigo, subtipo_codigo):
        if subtipo_codigo in self.CONFIG_ESPECIAL_POR_SUBTIPO:
            config = self.CONFIG_ESPECIAL_POR_SUBTIPO[subtipo_codigo].copy()
            config['es_config_especial'] = True
            return config
        return None

    def obtener_nombre_material_especial(self, material_codigo, subtipo_codigo):
        config = self.obtener_config_especial(material_codigo, subtipo_codigo)
        if config and 'nombre_material' in config:
            return config['nombre_material']
        return self.DIC_CATEGORIA_MOSTRAR.get(material_codigo, f"MATERIAL-{material_codigo}")

    def obtener_prefijo_clave_especial(self, material_codigo, subtipo_codigo):
        config = self.obtener_config_especial(material_codigo, subtipo_codigo)
        if config and 'prefijo_clave' in config:
            return config['prefijo_clave']
        return self.DIC_CATEGORIA.get(material_codigo, f"C{material_codigo}")

    def obtener_nombre_subcategoria_especial(self, material_codigo, subtipo_codigo):
        config = self.obtener_config_especial(material_codigo, subtipo_codigo)
        if config and 'subcategoria_nombre' in config:
            return config['subcategoria_nombre']
        return self.DIC_SUBCATEGORIA_MOSTRAR.get(subtipo_codigo, f"Subtipo-{subtipo_codigo}")

    def generar_clave_registro(self, codigo):
        if not self.es_codigo_valido(codigo):
            return f"ERR{codigo}".upper()
        d1 = codigo[0]
        d23 = codigo[1:3]
        d4 = codigo[3]
        prefijo = self.obtener_prefijo_clave_especial(d1, d23)
        subcategoria = self.DIC_SUBCATEGORIA.get(d23, f"S{d23}").upper()
        medida = self.obtener_medida_numerica(d1, d4)
        return f"{prefijo}{subcategoria}{medida}".upper()

    def generar_clave_mostrar(self, codigo):
        if not self.es_codigo_valido(codigo):
            return f"ERR-{codigo}"
        d1 = codigo[0]
        d23 = codigo[1:3]
        d4 = codigo[3]
        categoria = self.obtener_nombre_material_especial(d1, d23)
        subtipo = self.obtener_nombre_subcategoria_especial(d1, d23)
        medida = self.obtener_medida_legible(d1, d4)
        return f"{categoria}-{subtipo}-{medida}"

    def obtener_codigo_numerico_con_prefijo(self, codigo):
        return f"{self.PREFIJO_CODIGO_NUMERICO}{codigo}"

    def generar_texto_subtipo_legible(self, material_codigo, subtipo_codigo):
        try:
            titulo_pagina = self.obtener_titulo_pagina(material_codigo)
            subtipo_nombre = self.obtener_nombre_subcategoria_especial(material_codigo, subtipo_codigo)
            titulo_pagina_limpio = titulo_pagina.replace('-', ' ').strip()
            subtipo_nombre_limpio = subtipo_nombre.replace('°', '').strip()
            texto_completo = f"{subtipo_nombre_limpio} {titulo_pagina_limpio}"
            texto_completo = ' '.join(texto_completo.split())
            texto_completo = texto_completo.upper()
            if len(texto_completo) > 40:
                texto_completo = f"{subtipo_nombre_limpio} {titulo_pagina_limpio[:15]}"
                texto_completo = texto_completo.upper()
            return texto_completo
        except Exception as e:
            return f"SUBTIPO{subtipo_codigo} {self.obtener_titulo_pagina(material_codigo)}".upper()

    def ordenar_subtipos_personalizado(self, subtipos):
        if not self.ORDEN_SUBTIPOS_PERSONALIZADO:
            return sorted(subtipos)
        orden_dict = {subtipo: idx for idx, subtipo in enumerate(self.ORDEN_SUBTIPOS_PERSONALIZADO)}
        subtipos_ordenados = []
        subtipos_no_ordenados = []
        for subtipo in subtipos:
            if subtipo in orden_dict:
                subtipos_ordenados.append(subtipo)
            else:
                subtipos_no_ordenados.append(subtipo)
        subtipos_ordenados.sort(key=lambda x: orden_dict[x])
        subtipos_no_ordenados.sort()
        return subtipos_ordenados + subtipos_no_ordenados

    def ordenar_codigos_por_subtipo_personalizado(self, codigos):
        if not codigos:
            return []
        subtipos_unicos = list(set(codigo[1:3] for codigo in codigos))
        subtipos_ordenados = self.ordenar_subtipos_personalizado(subtipos_unicos)
        codigos_ordenados = []
        for subtipo in subtipos_ordenados:
            codigos_subtipo = [codigo for codigo in codigos if codigo[1:3] == subtipo]
            codigos_subtipo.sort(key=lambda x: x[3])
            codigos_ordenados.extend(codigos_subtipo)
        return codigos_ordenados

    def validar_codigo_completo(self, codigo):
        try:
            if not self.es_codigo_valido(codigo):
                return False, "Código no válido (debe ser 4 caracteres: Material 0-Z, Subtipo 00-ZZ, Medida 0-F)"
            material = codigo[0]
            subtipo = codigo[1:3]
            medida = codigo[3]
            if material not in self.RESTRICCIONES_MATERIAL:
                return False, f"Material '{material}' no existe"
            if subtipo not in self.DIC_SUBCATEGORIA:
                return False, f"Subtipo '{subtipo}' no existe"
            if material not in self.RESTRICCIONES_MATERIAL_SUBTIPO:
                return False, f"No hay restricciones definidas para material '{material}'"
            if subtipo not in self.RESTRICCIONES_MATERIAL_SUBTIPO[material]:
                return False, f"Subtipo no disponible para este material"
            sistema = self.obtener_sistema_medidas(material)
            medidas = self.MEDIDAS.get(sistema, {}).get('numerico', {})
            if medida not in medidas:
                return False, f"Medida '{medida}' no existe en el sistema '{sistema}'"
            if medida not in self.RESTRICCIONES_MATERIAL[material]:
                return False, f"Medida no disponible para este material"
            if subtipo not in self.RESTRICCIONES_SUBTIPO:
                return False, f"No hay restricciones definidas para subtipo '{subtipo}'"
            if medida not in self.RESTRICCIONES_SUBTIPO[subtipo]:
                return False, f"Medida no disponible para este subtipo"
            return True, ""
        except Exception as e:
            return False, f"Error inesperado: {str(e)}"

    def filtrar_codigos_a_evitar(self, codigos):
        if not self.CODIGOS_A_EVITAR:
            return codigos, []
        codigos_filtrados = []
        codigos_omitidos = []
        for codigo in codigos:
            if codigo in self.CODIGOS_A_EVITAR:
                codigos_omitidos.append(codigo)
            else:
                codigos_filtrados.append(codigo)
        return codigos_filtrados, codigos_omitidos

    # ====================================================================
    # Utilidades nuevas (no existían como funciones sueltas en el prototipo)
    # ====================================================================
    def materiales(self) -> list[str]:
        """Claves de materiales existentes, en orden 0-9, A-Z."""
        claves = set(self.DIC_CATEGORIA) | set(self.DIC_CATEGORIA_MOSTRAR) | set(self.RESTRICCIONES_MATERIAL)
        return sorted(claves, key=lambda c: (self.MATERIALES_ORDEN.index(c) if c in self.MATERIALES_ORDEN else 99, c))

    def subtipos_de_material(self, material: str) -> list[str]:
        subs = self.RESTRICCIONES_MATERIAL_SUBTIPO.get(material, [])
        return self.ordenar_subtipos_personalizado(list(subs))

    def medidas_de_codigo(self, material: str, subtipo: str) -> list[str]:
        """Medidas que realmente existen para (material, subtipo) según las restricciones."""
        permitidas_mat = set(self.RESTRICCIONES_MATERIAL.get(material, []))
        permitidas_sub = self.RESTRICCIONES_SUBTIPO.get(subtipo, [])
        sistema = self.obtener_sistema_medidas(material)
        existentes = self.MEDIDAS.get(sistema, {}).get("numerico", {})
        return [m for m in permitidas_sub if m in permitidas_mat and m in existentes]

    def todos_los_codigos(self, materiales: Optional[Iterable[str]] = None,
                          aplicar_evitar: bool = True) -> Iterator[str]:
        """Genera todos los códigos válidos según las restricciones (sustituye a codigos.txt).

        Equivale a validar cada línea de codigos.txt, pero sin un archivo de 1.6 millones de filas.
        Si el usuario agrega un material, subtipo o medida, aparece aquí automáticamente.
        """
        filtro = set(materiales) if materiales is not None else None
        evitar = set(self.CODIGOS_A_EVITAR) if aplicar_evitar else set()
        for material in self.materiales():
            if filtro is not None and material not in filtro:
                continue
            for subtipo in self.subtipos_de_material(material):
                for medida in self.RESTRICCIONES_SUBTIPO.get(subtipo, []):
                    codigo = f"{material}{subtipo}{medida}"
                    if codigo in evitar:
                        continue
                    if self.validar_codigo_completo(codigo)[0]:
                        yield codigo

    def rango_materiales(self, inicio: str, fin: str) -> list[str]:
        """'7' a 'C' -> ['7','8','9','A','B','C']. Lanza ValueError si el rango no es válido."""
        inicio, fin = inicio.strip().upper(), fin.strip().upper()
        orden = self.MATERIALES_ORDEN
        if inicio not in orden or fin not in orden:
            raise ValueError(f"Rango inválido: {inicio}-{fin}")
        i, f = orden.index(inicio), orden.index(fin)
        if i > f:
            raise ValueError(f"Rango inválido: {inicio}-{fin} (el inicio va después del fin)")
        return orden[i:f + 1]

    def parsear_materiales(self, texto: str) -> tuple[list[str], str]:
        """Entiende '7-C', '0,7,A,C' o '' (todos). Devuelve (lista, etiqueta_para_nombre_de_archivo)."""
        texto = (texto or "").strip().upper()
        if not texto:
            return [], ""
        if "-" in texto and "," not in texto:
            a, b = texto.split("-", 1)
            return self.rango_materiales(a, b), f"{a.strip()}-{b.strip()}"
        lista = [m.strip() for m in texto.split(",") if m.strip()]
        malos = [m for m in lista if m not in self.MATERIALES_ORDEN]
        if malos:
            raise ValueError(f"Materiales no válidos: {', '.join(malos)}")
        return lista, "manual_" + "_".join(lista)
